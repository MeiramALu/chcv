import hmac
import json
import random
import re
import time
import uuid
from collections import Counter
from datetime import timedelta
from functools import wraps

from django.conf import settings
from django.contrib import messages
from django.core.files.base import ContentFile
from django.db.models import Avg, Sum
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_GET, require_POST

from . import analytics, fuzzy, mnemonics, usability
from .context import SESSION_KEY, current_student
from .models import Artwork, Event, Student, SusResponse
from .services import device, images, tts

TEACHER_KEY = 'teacher_ok'


def safe_next(request, value, default='home'):
    """Ашық redirect-ке жол бермейді: тек өз сайтымыздың жолы."""
    if value and url_has_allowed_host_and_scheme(value, {request.get_host()}, request.is_secure()):
        return value
    return reverse(default)


def to_int(value, default=0, lo=0, hi=10_000):
    try:
        return max(lo, min(hi, int(float(value))))
    except (TypeError, ValueError, OverflowError):
        return default


# ---------- ересектер қақпасы (мұғалім PIN-і) ----------

def teacher_required(view):
    """TEACHER_PIN берілсе — мұғалім беттері мен баптаулар PIN-мен ашылады."""
    @wraps(view)
    def wrapper(request, *args, **kwargs):
        if settings.TEACHER_PIN and not request.session.get(TEACHER_KEY):
            return redirect(f"{reverse('unlock')}?next={request.get_full_path()}")
        return view(request, *args, **kwargs)
    return wrapper


def unlock(request):
    nxt = safe_next(request, request.GET.get('next') or request.POST.get('next'), 'teacher')
    if not settings.TEACHER_PIN:
        return redirect(nxt)
    error = ''
    if request.method == 'POST':
        locked_until = request.session.get('pin_locked_until', 0)
        if time.time() < locked_until:
            error = 'Тым көп қате. Бір минуттан кейін қайталаңыз.'
        elif hmac.compare_digest(request.POST.get('pin', ''), settings.TEACHER_PIN):
            request.session[TEACHER_KEY] = True
            request.session['pin_fails'] = 0
            return redirect(nxt)
        else:
            fails = request.session.get('pin_fails', 0) + 1
            request.session['pin_fails'] = fails
            if fails >= 5:
                request.session['pin_locked_until'] = time.time() + 60
                request.session['pin_fails'] = 0
            error = 'PIN қате'
    return render(request, 'core/unlock.html', {'next': nxt, 'error': error})


def lock(request):
    request.session.pop(TEACHER_KEY, None)
    return redirect('home')


# ---------- беттер ----------

def home(request):
    return render(request, 'core/home.html', {
        'slots': mnemonics.SLOTS,
        'card_count': mnemonics.card_count(),
    })


def studio(request, mode, kiosk=False):
    st = current_student(request)
    return render(request, 'core/studio.html', {
        'mode': mode,
        'kiosk': kiosk or request.GET.get('kiosk') == '1',
        'pg': 'kiosk' if kiosk else mode,
        'data': mnemonics.client_data(),
        'prefs': st.settings_dict(),
    })


def kiosk(request):
    """Терминал/киоск режимі: толық экран, ірі нысаналар, әрекетсіздіктен кейін автоматты қайта бастау."""
    return studio(request, 'learn', kiosk=True)


def gallery(request):
    st = current_student(request)
    return render(request, 'core/gallery.html', {'artworks': st.artworks.all()[:60]})


@require_POST
def delete_artwork(request, pk):
    art = get_object_or_404(Artwork, pk=pk, student=current_student(request))
    art.image.delete(save=False)
    art.delete()
    messages.success(request, 'Сурет өшірілді')
    return redirect('gallery')


@teacher_required
def teacher(request):
    st = current_student(request)
    arts = st.artworks.all()
    return render(request, 'core/teacher.html', {
        'kpi': _kpis(st, arts),
        'charts': _charts(arts),
        'tts_status': tts.status(),
        'pin_on': bool(settings.TEACHER_PIN),
    })


def _kpis(st, arts):
    agg = arts.aggregate(sec=Avg('seconds'), fixes=Sum('fixes'))
    m = analytics.metrics(st.events.all())
    return [
        (arts.count(), 'Салынған суреттер'),
        (f"{round(agg['sec'] or 0)} с", 'Сөйлем құраудың орташа уақыты'),
        (agg['fixes'] or 0, 'Автоматты түзетілген сөздер'),
        (st.stars, 'Жиналған ұпай'),
        (f"{m['tsr']:g}%" if m['tsr'] is not None else '—', 'Task Success Rate'),
        (f"{m['tot_median']:g} с" if m['tot_median'] is not None else '—', 'Time on Task (медиана)'),
        (f"{m['error_rate']:g}%" if m['error_rate'] is not None else '—', 'Error Rate'),
        (st.events.count(), 'Журналдағы оқиға'),
    ]


def _charts(arts):
    today = timezone.localdate()
    days = [today - timedelta(days=i) for i in range(13, -1, -1)]
    by_day = {d: [] for d in days}
    words = Counter()
    inputs = Counter()
    for a in arts:
        d = timezone.localtime(a.created).date()
        if d in by_day:
            by_day[d].append(a.seconds)
        words.update(a.selection().values())
        inputs['card'] += max(0, a.cards - a.typed - a.voice)
        inputs['typed'] += a.typed
        inputs['voice'] += a.voice
    color_of = {c['k']: s['color'] for s in mnemonics.SLOTS for c in mnemonics.CARDS[s['id']]}
    top = words.most_common(7)
    return {
        'labels': [d.strftime('%d.%m') for d in days],
        'daily': [len(by_day[d]) for d in days],
        'time': [round(sum(v) / len(v)) if v else None for v in by_day.values()],
        'inputs': [inputs['card'], inputs['typed'], inputs['voice']],
        'top': {'labels': [w for w, _ in top], 'values': [n for _, n in top],
                'colors': [color_of.get(w, '#1F2A44') for w, _ in top]},
    }


# ---------- зерттеу: аналитика, A/B, SUS, аудит ----------

@teacher_required
def analytics_view(request):
    """Барлық оқушылар бойынша: метрикалар, A/B салыстыру, heatmap, сессия журналы."""
    events = list(Event.objects.select_related('student')[:20000])
    sus_rows = list(SusResponse.objects.all())
    page = request.GET.get('page', 'learn')
    if page not in analytics.STUDIO_PAGES + ('home', 'gallery'):
        page = 'learn'
    sus_scores = [r.score for r in sus_rows]
    sus_avg = round(sum(sus_scores) / len(sus_scores), 1) if sus_scores else None
    overall = analytics.metrics(events)
    overall.pop('tot_values', None)
    ab = analytics.ab_report(events, sus_rows)
    for v in ('A', 'B'):
        ab[v].pop('tot_values', None)
    return render(request, 'core/analytics.html', {
        'overall': overall,
        'ab': ab,
        'sus_avg': sus_avg,
        'sus_grade': analytics.sus_grade(sus_avg) if sus_avg is not None else None,
        'sus_count': len(sus_rows),
        'page': page,
        'pages': ['learn', 'create', 'kiosk', 'home', 'gallery'],
        'targets': analytics.top_targets(events, page),
        'heat': analytics.heatmap_points(events, page),
        'log': events[:40],
        'students': Student.objects.all(),
    })


def sus(request):
    st = current_student(request)
    answers = [None] * 10
    result = None
    error = ''
    if request.method == 'POST':
        answers = [to_int(request.POST.get(f'q{i}'), 0, 0, 5) for i in range(1, 11)]
        try:
            score = analytics.sus_score(answers)
        except ValueError:
            error = 'Барлық 10 сұраққа жауап беріңіз.'
        else:
            SusResponse.objects.create(student=st, variant=st.variant, answers=answers, score=score,
                                       respondent=request.POST.get('respondent', '').strip()[:60])
            grade, word = analytics.sus_grade(score)
            result = {'score': score, 'grade': grade, 'word': word}
    return render(request, 'core/sus.html', {
        'questions': list(enumerate(analytics.SUS_QUESTIONS, 1)),
        'answers': answers, 'result': result, 'error': error,
        'history': SusResponse.objects.filter(student=st)[:8],
    })


def usability_view(request):
    sev_counts = Counter()
    for h in usability.HEURISTICS:
        for f in h['findings']:
            sev_counts[f['status']] += 1
    return render(request, 'core/usability.html', {
        'heuristics': usability.HEURISTICS, 'severity': usability.SEVERITY,
        'walk_q': usability.WALK_QUESTIONS, 'walk': usability.WALKTHROUGH,
        'fixed': sev_counts['fixed'], 'open': sev_counts['open'],
    })


# ---------- оқушылар мен баптаулар ----------

@require_POST
def switch_student(request):
    st = get_object_or_404(Student, pk=request.POST.get('student'))
    request.session[SESSION_KEY] = st.pk
    return redirect(safe_next(request, request.POST.get('next')))


@require_POST
@teacher_required
def add_student(request):
    name = request.POST.get('name', '').strip()[:60]
    if name:
        # A/B: жаңа оқушылар кезекпен A, B нұсқаға бөлінеді
        variant = 'AB'[Student.objects.count() % 2]
        st = Student.objects.create(name=name, variant=variant)
        request.session[SESSION_KEY] = st.pk
        messages.success(request, f'«{name}» қосылды (нұсқа {variant})')
    return redirect('teacher')


@require_POST
@teacher_required
def save_settings(request):
    st = current_student(request)
    for f in ('syllables', 'first_letter', 'auto_speak', 'big_font'):
        setattr(st, f, request.POST.get(f) == 'on')
    try:
        st.rate = min(1.3, max(0.6, float(request.POST.get('rate', st.rate))))
    except ValueError:
        pass
    if request.POST.get('variant') in ('A', 'B'):
        st.variant = request.POST['variant']
    st.save()
    messages.success(request, 'Баптаулар сақталды')
    return redirect('teacher')


@require_POST
@teacher_required
def reset_stats(request):
    st = current_student(request)
    for a in st.artworks.all():
        a.image.delete(save=False)
    st.artworks.all().delete()
    st.events.all().delete()
    st.sus.all().delete()
    st.stars = 0
    st.save(update_fields=['stars'])
    messages.success(request, 'Статистика тазаланды')
    return redirect('teacher')


# ---------- API ----------

TTS_BURST = 40        # 10 минутта бір сессияның кэште жоқ синтезі
TTS_WINDOW = 600


@require_GET
def api_tts(request):
    text = request.GET.get('t', '')
    if text.strip() and not tts.cached_url(text):
        now = time.time()
        recent = [t for t in request.session.get('tts_hits', []) if now - t < TTS_WINDOW]
        if len(recent) >= TTS_BURST:
            return JsonResponse({'url': None, 'error': 'Тым жиі сұраныс'}, status=429)
        recent.append(now)
        request.session['tts_hits'] = recent
    try:
        return JsonResponse({'url': tts.synthesize(text)})
    except tts.TTSUnavailable as e:
        return JsonResponse({'url': None, 'error': str(e)}, status=503)


@require_GET
def api_suggest(request):
    return JsonResponse({'items': fuzzy.suggest(request.GET.get('q', '')[:60])})


EVENT_KINDS = {'page', 'click', 'pick', 'unpick', 'clear', 'locked', 'not_found', 'fix', 'voice', 'typed',
               'hint', 'generate', 'generate_ok', 'generate_fail', 'retry', 'command', 'key', 'scan', 'idle'}
_clean = re.compile(r'[\x00-\x1f<>]')


@require_POST
def api_events(request):
    """Интерфейс оқиғаларының пакеті (heatmap, сессия журналы, юзабилити-метрикалар)."""
    try:
        body = json.loads(request.body or b'{}')
    except json.JSONDecodeError:
        return JsonResponse({'error': 'JSON қате'}, status=400)
    st = current_student(request)
    pv = _clean.sub('', str(body.get('pv', '')))[:24]
    page = _clean.sub('', str(body.get('page', '')))[:20]
    if not pv or not page:
        return JsonResponse({'error': 'pv/page керек'}, status=400)
    rows = []
    for e in (body.get('events') or [])[:100]:
        if not isinstance(e, dict) or e.get('k') not in EVENT_KINDS:
            continue
        coord = lambda v: None if v is None else max(0.0, min(1.0, float(v))) if isinstance(v, (int, float)) else None
        rows.append(Event(
            student=st, pv=pv, page=page, variant=st.variant, kind=e['k'],
            ms=to_int(e.get('t'), 0, 0, 86_400_000),
            x=coord(e.get('x')), y=coord(e.get('y')),
            target=_clean.sub('', str(e.get('tg', '')))[:60],
            value=_clean.sub('', str(e.get('v', '')))[:120],
        ))
    Event.objects.bulk_create(rows)
    return JsonResponse({'saved': len(rows)})


@require_POST
def api_generate(request):
    try:
        body = json.loads(request.body or b'{}')
    except json.JSONDecodeError:
        return JsonResponse({'error': 'JSON қате'}, status=400)
    if not isinstance(body, dict):
        return JsonResponse({'error': 'JSON қате'}, status=400)
    cards = mnemonics.resolve(body.get('selection') if isinstance(body.get('selection'), dict) else {})
    if 'who' not in cards or 'act' not in cards:
        return JsonResponse({'error': '«Кім?» және «Не істейді?» қадамдары міндетті'}, status=400)

    st = current_student(request)
    last = st.artworks.first()
    if last and settings.GENERATE_COOLDOWN and \
            (timezone.now() - last.created).total_seconds() < settings.GENERATE_COOLDOWN:
        return JsonResponse({'error': 'Сәл күте тұрыңыз, алдыңғы сурет енді ғана салынды'}, status=429)

    stats = body.get('stats') if isinstance(body.get('stats'), dict) else {}
    num = lambda k: to_int(stats.get(k))
    mode = 'learn' if body.get('mode') == 'learn' else 'create'
    art = Artwork(
        student=st, mode=mode,
        sentence=mnemonics.sentence_text(cards), prompt=mnemonics.build_prompt(cards),
        seed=random.randint(1, 999_999),
        seconds=num('seconds'), cards=num('cards'), typed=num('typed'),
        fixes=num('fixes'), voice=num('voice'), hints=num('hints'),
        **{sid: c['k'] for sid, c in cards.items()},
    )
    error = None
    try:
        data = images.generate(art.prompt, art.seed)
        art.image.save(f'{uuid.uuid4().hex[:12]}.jpg', ContentFile(data), save=False)
        art.ok = True
    except images.ImageError as e:
        error = str(e)
    art.save()

    gained = 3 + (len(cards) if mode == 'learn' else 0)
    st.stars += gained
    st.save(update_fields=['stars'])
    return JsonResponse({
        'id': art.pk, 'ok': art.ok, 'image': art.image.url if art.ok else None, 'error': error,
        'sentence': art.sentence, 'prompt': art.prompt, 'stars': st.stars, 'gained': gained,
        'emojis': art.emojis(),
    })


# ---------- құрылғылар үшін API (ESP32 / STM32 + OLED) ----------

def _device_ok(request):
    key = settings.DEVICE_TOKEN
    return not key or hmac.compare_digest(request.GET.get('key', ''), key)


@require_GET
def api_device_latest(request):
    """Соңғы сурет туралы ықшам JSON: OLED-ке жол-жолмен шығаруға дайын (ASCII)."""
    if not _device_ok(request):
        return JsonResponse({'error': 'key қате'}, status=403)
    sid = to_int(request.GET.get('student'), 0, 0, 10**9)
    st = Student.objects.filter(pk=sid).first() if sid else None
    art = (st.artworks.first() if st else Artwork.objects.first())
    st = st or (art.student if art else None)
    return JsonResponse(device.artwork_payload(art, st.stars if st else 0))


@require_GET
def api_device_cards(request):
    if not _device_ok(request):
        return JsonResponse({'error': 'key қате'}, status=403)
    return JsonResponse({'slots': device.cards_payload()})
