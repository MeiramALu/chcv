"""Юзабилити-метрикалар: Task Success Rate, Time on Task, Error Rate, SUS, A/B салыстыру, heatmap.

Анықтамалар (13-14-апта):
  • Тапсырма — студиядағы (learn/create) бір бет ашылуы (`pv`), онда кемінде бір таңдау болған.
  • Сәтті тапсырма — сол `pv` ішінде `generate_ok` оқиғасы бар (сурет/эскиз алынды).
  • Time on Task — бірінші таңдаудан `generate_ok`-ке дейінгі уақыт, тек сәтті тапсырмалар үшін (медиана).
  • Қате — `locked` (құлыпталған қадамға басу), `not_found` (сөз табылмады), `generate_fail`.
  • Error Rate — қате саны / (қате + таңдау) әрекеттері.
"""
import math
from collections import defaultdict
from statistics import mean, median

STUDIO_PAGES = ('learn', 'create', 'kiosk')
ERROR_KINDS = ('locked', 'not_found', 'generate_fail')

SUS_QUESTIONS = [
    'Бұл жүйені жиі қолданғым келеді деп ойлаймын.',
    'Жүйе қажеттіден тыс күрделі болып көрінді.',
    'Жүйені қолдану оңай болды.',
    'Жүйені қолдануға техникалық маманның көмегі керек болар еді.',
    'Жүйенің түрлі функциялары жақсы үйлесім тапқан.',
    'Жүйеде үйлесімсіздік тым көп болды.',
    'Көпшілік адам бұл жүйені тез үйреніп алады деп ойлаймын.',
    'Жүйені пайдалану өте ыңғайсыз болды.',
    'Жүйені қолдануға өзімді сенімді сездім.',
    'Жүйемен жұмыс істей бастамас бұрын көп нәрсені үйренуім керек болды.',
]


# ---------- SUS ----------

def sus_score(answers):
    """10 жауап (1–5) → 0–100. Тақ сұрақ: жауап−1; жұп сұрақ: 5−жауап; қосынды × 2.5."""
    if len(answers) != 10 or any(not isinstance(a, int) or not 1 <= a <= 5 for a in answers):
        raise ValueError('SUS: 10 жауап (1–5) керек')
    total = sum((a - 1) if i % 2 == 0 else (5 - a) for i, a in enumerate(answers))
    return total * 2.5


def sus_grade(score):
    """Sauro & Lewis бойынша сөздік баға."""
    if score >= 85:
        return 'A', 'тамаша'
    if score >= 72:
        return 'B', 'жақсы'
    if score >= 68:
        return 'C', 'орташадан жоғары'
    if score >= 51:
        return 'D', 'орташадан төмен'
    return 'F', 'нашар'


# ---------- тапсырма метрикалары ----------

def _tasks(events):
    """Оқиғалар → {pv: {...}}; тек студиядағы, кемінде бір таңдауы бар `pv`."""
    by_pv = defaultdict(list)
    for e in events:
        if e.page in STUDIO_PAGES:
            by_pv[e.pv].append(e)
    tasks = {}
    for pv, evs in by_pv.items():
        evs.sort(key=lambda e: (e.ms, e.pk or 0))
        picks = [e for e in evs if e.kind == 'pick']
        if not picks:
            continue
        ok = next((e for e in evs if e.kind == 'generate_ok'), None)
        tasks[pv] = {
            'success': ok is not None,
            'time': max(0, ok.ms - picks[0].ms) / 1000 if ok else None,
            'errors': sum(1 for e in evs if e.kind in ERROR_KINDS),
            'actions': len(picks),
            'variant': evs[0].variant,
            'student': evs[0].student_id,
        }
    return tasks


def metrics(events):
    """Оқиғалар жиыны бойынша TSR / ToT / Error Rate."""
    tasks = _tasks(list(events))
    n = len(tasks)
    done = [t for t in tasks.values() if t['success']]
    times = [t['time'] for t in done if t['time'] is not None]
    errors = sum(t['errors'] for t in tasks.values())
    actions = sum(t['actions'] for t in tasks.values())
    return {
        'tasks': n,
        'success': len(done),
        'tsr': round(100 * len(done) / n, 1) if n else None,
        'tot_median': round(median(times), 1) if times else None,
        'tot_mean': round(mean(times), 1) if times else None,
        'tot_values': times,
        'errors': errors,
        'errors_per_task': round(errors / n, 2) if n else None,
        'error_rate': round(100 * errors / (errors + actions), 1) if (errors + actions) else None,
    }


def _norm_p(z):
    return 2 * (1 - 0.5 * (1 + math.erf(abs(z) / math.sqrt(2))))


def two_proportion_p(s1, n1, s2, n2):
    """Екі үлестің айырмасы үшін екіжақты p-мән (z-тест)."""
    if not n1 or not n2:
        return None
    p = (s1 + s2) / (n1 + n2)
    se = math.sqrt(p * (1 - p) * (1 / n1 + 1 / n2))
    if se == 0:
        return 1.0
    return _norm_p((s1 / n1 - s2 / n2) / se)


def welch_p(a, b):
    """Екі орта уақыттың айырмасы (Welch t, қалыпты жуықтау)."""
    if len(a) < 2 or len(b) < 2:
        return None
    va = sum((x - mean(a)) ** 2 for x in a) / (len(a) - 1)
    vb = sum((x - mean(b)) ** 2 for x in b) / (len(b) - 1)
    se = math.sqrt(va / len(a) + vb / len(b))
    if se == 0:
        return 1.0
    return _norm_p((mean(a) - mean(b)) / se)


def ab_report(events, sus_rows):
    """A және B нұсқаларын салыстыру кестесі + мәнділік (p<0.05)."""
    events = list(events)
    res = {}
    for v in ('A', 'B'):
        m = metrics([e for e in events if e.variant == v])
        sus = [r.score for r in sus_rows if r.variant == v]
        m['sus'] = round(mean(sus), 1) if sus else None
        m['sus_n'] = len(sus)
        res[v] = m
    a, b = res['A'], res['B']
    p_tsr = two_proportion_p(a['success'], a['tasks'], b['success'], b['tasks'])
    p_tot = welch_p(a['tot_values'], b['tot_values'])
    enough = min(a['tasks'], b['tasks']) >= 5

    def verdict(p):
        if p is None or not enough:
            return 'деректер аз (әр нұсқада ≥ 5 тапсырма керек)'
        return 'айырмашылық мәнді (p<0.05)' if p < 0.05 else 'айырмашылық мәнді емес'

    winner = None
    if enough and p_tsr is not None and p_tsr < 0.05:
        winner = 'A' if (a['tsr'] or 0) > (b['tsr'] or 0) else 'B'
    elif enough and p_tot is not None and p_tot < 0.05:
        winner = 'A' if (a['tot_median'] or 1e9) < (b['tot_median'] or 1e9) else 'B'
    return {
        'A': a, 'B': b,
        'p_tsr': None if p_tsr is None else round(p_tsr, 3), 'tsr_verdict': verdict(p_tsr),
        'p_tot': None if p_tot is None else round(p_tot, 3), 'tot_verdict': verdict(p_tot),
        'winner': winner,
    }


# ---------- heatmap ----------

def heatmap_points(events, page, limit=4000):
    """Кликтердің салыстырмалы координаттары [[x, y], …] (0..1)."""
    pts = [[round(e.x, 3), round(e.y, 3)] for e in events
           if e.kind == 'click' and e.page == page and e.x is not None and e.y is not None]
    return pts[:limit]


def top_targets(events, page, n=8):
    """Ең жиі басылған элементтер (heatmap-қа сандық толықтыру)."""
    from collections import Counter
    c = Counter(e.target for e in events if e.kind == 'click' and e.page == page and e.target)
    return c.most_common(n)
