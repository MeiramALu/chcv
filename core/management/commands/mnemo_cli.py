"""CLI-интерфейс МнемоСурет: сөйлем мен сұранысты терминалдан құрастыру.

Интерактивті:      python manage.py mnemo_cli
Бір жолмен:        python manage.py mnemo_cli --who мысық --where ғарыш --act ұшады --json
Карточкалар тізімі: python manage.py mnemo_cli --list who
Сурет салу:        python manage.py mnemo_cli --who ит --act жүзеді --generate --student Айгерім
Метрикалар:        python manage.py mnemo_cli --stats
Шығу коды: 0 — сәтті, 2 — қате енгізу (скрипттерде қолдануға ыңғайлы).
"""
import json
import random
import uuid

from django.core.files.base import ContentFile
from django.core.management.base import BaseCommand, CommandError

from core import analytics, mnemonics
from core.models import Artwork, Event, Student
from core.services import images


class Command(BaseCommand):
    help = 'Командалық жолдан сөйлем құрастыру, сурет салу және метрикаларды көру'

    def add_arguments(self, p):
        for s in mnemonics.SLOTS:
            p.add_argument(f'--{s["id"]}', help=f'{s["q"]} ({s["role"]})')
        p.add_argument('--list', metavar='ҚАДАМ', choices=mnemonics.SLOT_IDS, help='қадамның карточкаларын көрсету')
        p.add_argument('--json', action='store_true', help='нәтижені JSON түрінде беру')
        p.add_argument('--generate', action='store_true', help='графикалық генераторға жіберіп, галереяға сақтау')
        p.add_argument('--student', help='оқушы аты (--generate үшін); жоқ болса құрылады')
        p.add_argument('--stats', action='store_true', help='TSR / Time on Task / Error Rate көрсету')

    def handle(self, *a, **o):
        if o['list']:
            return self.list_cards(o['list'], o['json'])
        if o['stats']:
            return self.stats(o['json'])
        picked = {s: o[s] for s in mnemonics.SLOT_IDS if o.get(s)}
        if not picked:
            picked = self.interactive()
        cards = mnemonics.resolve(picked)
        unknown = [f'{k}={v}' for k, v in picked.items() if k not in cards]
        if unknown:
            raise CommandError(f'Белгісіз карточка: {", ".join(unknown)} (тізім: --list <қадам>)')
        if 'who' not in cards or 'act' not in cards:
            raise CommandError('«who» (Кім?) және «act» (Не істейді?) міндетті')
        out = {
            'sentence': mnemonics.sentence_text(cards),
            'prompt': mnemonics.build_prompt(cards),
            'selection': {k: c['k'] for k, c in cards.items()},
        }
        if o['generate']:
            out.update(self.generate(cards, o['student']))
        if o['json']:
            self.stdout.write(json.dumps(out, ensure_ascii=False, indent=2))
        else:
            self.stdout.write(self.style.SUCCESS(out['sentence']))
            self.stdout.write(out['prompt'])
            if o['generate']:
                self.stdout.write(f"сурет: {out.get('image') or 'эскиз (генератор жауап бермеді)'}")

    # ---- режимдер ----

    def list_cards(self, slot, as_json):
        cards = mnemonics.CARDS[slot]
        if as_json:
            self.stdout.write(json.dumps([c['k'] for c in cards], ensure_ascii=False))
        else:
            for i, c in enumerate(cards, 1):
                self.stdout.write(f'{i:>2}. {c["e"]} {c["k"]}  ({c["syl"]})')

    def interactive(self):
        """Бес қадам: нөмір немесе сөз; бос жол — өткізіп жіберу."""
        picked = {}
        for s in mnemonics.SLOTS:
            cards = mnemonics.CARDS[s['id']]
            self.stdout.write(self.style.MIGRATE_HEADING(f'\n{s["mascot"]} {s["q"]}  — {s["rhyme"]}'))
            self.stdout.write('  ' + '   '.join(f'{i}) {c["e"]}{c["k"]}' for i, c in enumerate(cards, 1)))
            while True:
                try:
                    ans = input('> ').strip()
                except (EOFError, KeyboardInterrupt):
                    raise CommandError('Тоқтатылды')
                if not ans:
                    if s['id'] in ('who', 'act'):
                        self.stdout.write('Бұл қадам міндетті.')
                        continue
                    break
                card = cards[int(ans) - 1] if ans.isdigit() and 0 < int(ans) <= len(cards) else mnemonics.find_card(s['id'], ans)
                if card:
                    picked[s['id']] = card['k']
                    break
                self.stdout.write('Табылмады, қайталаңыз (нөмір немесе сөз).')
        return picked

    def generate(self, cards, student_name):
        st = (Student.objects.filter(name=student_name).first() if student_name else Student.objects.first()) \
            or Student.objects.create(name=student_name or 'Оқушы')
        art = Artwork(student=st, mode='create', sentence=mnemonics.sentence_text(cards),
                      prompt=mnemonics.build_prompt(cards), seed=random.randint(1, 999_999),
                      **{sid: c['k'] for sid, c in cards.items()})
        try:
            art.image.save(f'{uuid.uuid4().hex[:12]}.jpg', ContentFile(images.generate(art.prompt, art.seed)), save=False)
            art.ok = True
        except images.ImageError as e:
            self.stderr.write(f'Генератор қатесі: {e}')
        art.save()
        st.stars += 3
        st.save(update_fields=['stars'])
        return {'student': st.name, 'artwork_id': art.pk, 'image': art.image.url if art.ok else None}

    def stats(self, as_json):
        rows = {'барлығы': analytics.metrics(Event.objects.all())}
        for v in ('A', 'B'):
            rows[f'нұсқа {v}'] = analytics.metrics(Event.objects.filter(variant=v))
        for r in rows.values():
            r.pop('tot_values', None)
        if as_json:
            self.stdout.write(json.dumps(rows, ensure_ascii=False, indent=2))
            return
        self.stdout.write(f'{"":<10}{"тапсырма":>9}{"TSR %":>8}{"ToT с":>8}{"қате/тапс.":>12}{"ErrRate %":>11}')
        for name, r in rows.items():
            f = lambda v: '—' if v is None else v
            self.stdout.write(f'{name:<10}{r["tasks"]:>9}{f(r["tsr"]):>8}{f(r["tot_median"]):>8}'
                              f'{f(r["errors_per_task"]):>12}{f(r["error_rate"]):>11}')
