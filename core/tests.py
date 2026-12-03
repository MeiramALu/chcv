import json
from unittest import mock

from django.test import TestCase, override_settings

from . import fuzzy, mnemonics
from .models import Artwork, Student
from .services import images, tts


class SentenceTests(TestCase):
    def sel(self, **kw):
        return mnemonics.resolve(kw)

    def test_full_sentence_is_grammatical(self):
        c = self.sel(who='мысық', where='ғарыш', act='ұшады', look='кемпірқосақ', style='мультфильм')
        self.assertEqual(mnemonics.sentence_text(c),
                         'Мысық ғарышта ұшады. Кемпірқосақ түсті суретті мультфильм стилінде саламыз.')

    def test_partial_sentences(self):
        self.assertEqual(mnemonics.sentence_text(self.sel(who='ит', act='жүзеді')), 'Ит жүзеді.')
        self.assertEqual(mnemonics.sentence_text(self.sel(who='қыз', where='киіз үй', act='ән салады', look='түнгі')),
                         'Қыз киіз үйдің жанында ән салады. Түнгі сурет саламыз.')
        self.assertEqual(mnemonics.sentence_text(self.sel(who='аю', act='кітап оқиды', style='акварель')),
                         'Аю кітап оқиды. Суретті акварельмен саламыз.')

    def test_every_card_has_required_fields(self):
        for sid, cards in mnemonics.CARDS.items():
            for c in cards:
                self.assertTrue({'k', 'syl', 'e', 'en'} <= c.keys(), c)
                self.assertEqual(c['syl'].replace('-', ''), c['k'], 'буын сөзбен сәйкес емес')
                if sid == 'where':
                    self.assertIn('loc', c)
                if sid in ('look', 'style'):
                    self.assertIn('phr', c)

    def test_prompt_built_only_from_cards(self):
        c = self.sel(who='робот', act='билейді', where='бақ')
        p = mnemonics.build_prompt(c)
        self.assertTrue(p.startswith('a friendly robot dancing in a flower garden'))
        self.assertIn('safe for kids', p)
        self.assertEqual(mnemonics.resolve({'who': '<script>', 'act': 'ұшады'}), {'act': mnemonics.find_card('act', 'ұшады')})


class FuzzyTests(TestCase):
    def top(self, q):
        r = fuzzy.suggest(q)
        return r[0]['k'] if r else None

    def test_dysgraphia_errors(self):
        cases = {
            'мысык': 'мысық',     # орыс әрпі
            'дақ': 'бақ',         # б↔д айна әріп
            'орамн': 'орман',     # орын ауыстыру
            'жугиреди': 'жүгіреді',
            'кемпирқосак': 'кемпірқосақ',
            'айдахар': 'айдаһар',
            'теңізде': 'теңіз',   # септік түрі
        }
        for typed, want in cases.items():
            self.assertEqual(self.top(typed), want, typed)

    def test_empty_and_noise(self):
        self.assertEqual(fuzzy.suggest(''), [])
        self.assertEqual(fuzzy.suggest('щщщщщщщщ'), [])


class TTSTests(TestCase):
    def test_caps_are_lowercased_for_speech(self):
        self.assertEqual(tts.normalize('Қызыл түлкі сұрайды: суретте КІМ болады?'),
                         'Қызыл түлкі сұрайды: суретте кім болады?')
        self.assertEqual(tts.normalize('ол НЕ ІСТЕЙДІ?'), 'ол не істейді?')

    @override_settings(ELEVENLABS_API_KEY='', EDGE_TTS_FALLBACK=False)
    def test_api_without_key_returns_503(self):
        r = self.client.get('/api/tts/', {'t': 'сәлем'})
        self.assertEqual(r.status_code, 503)
        self.assertIsNone(r.json()['url'])


class PagesTests(TestCase):
    def test_pages_render(self):
        for url in ('/', '/learn/', '/create/', '/gallery/', '/teacher/'):
            with mock.patch.object(tts, 'status', return_value={'ok': True, 'msg': 'ok'}):
                r = self.client.get(url)
            self.assertEqual(r.status_code, 200, url)
        self.assertEqual(Student.objects.count(), 1)

    def test_generate_saves_artwork_and_stars(self):
        with mock.patch.object(images, 'generate', return_value=b'\xff\xd8fakejpeg'):
            r = self.client.post('/api/generate/', json.dumps({
                'selection': {'who': 'мысық', 'act': 'ұшады', 'where': 'ғарыш'},
                'stats': {'seconds': 30, 'cards': 3}, 'mode': 'learn',
            }), content_type='application/json')
        d = r.json()
        self.assertTrue(d['ok'])
        self.assertEqual(d['sentence'], 'Мысық ғарышта ұшады.')
        self.assertEqual(d['gained'], 6)
        a = Artwork.objects.get()
        self.assertTrue(a.image.name.startswith('art/'))
        a.image.delete(save=False)

    def test_generate_offline_fallback(self):
        with mock.patch.object(images, 'generate', side_effect=images.ImageError('down')):
            r = self.client.post('/api/generate/', json.dumps({'selection': {'who': 'ит', 'act': 'жүзеді'}}),
                                 content_type='application/json')
        self.assertFalse(r.json()['ok'])
        self.assertEqual(Artwork.objects.count(), 1)

    def test_generate_requires_who_and_act(self):
        r = self.client.post('/api/generate/', json.dumps({'selection': {'who': 'ит'}}), content_type='application/json')
        self.assertEqual(r.status_code, 400)


# ---------- 9–15-апта: жаңа мүмкіндіктер ----------
from io import StringIO

from django.core.management import call_command

from . import analytics
from .models import Event, SusResponse
from .services import device


def post_json(client, url, data):
    return client.post(url, json.dumps(data), content_type='application/json')


class SusTests(TestCase):
    def test_score_formula(self):
        self.assertEqual(analytics.sus_score([5, 1, 5, 1, 5, 1, 5, 1, 5, 1]), 100)
        self.assertEqual(analytics.sus_score([1, 5, 1, 5, 1, 5, 1, 5, 1, 5]), 0)
        self.assertEqual(analytics.sus_score([3] * 10), 50)

    def test_invalid_answers(self):
        for bad in ([3] * 9, [0] * 10, [6] * 10, ['a'] * 10):
            with self.assertRaises(ValueError):
                analytics.sus_score(bad)

    def test_grade(self):
        self.assertEqual(analytics.sus_grade(90)[0], 'A')
        self.assertEqual(analytics.sus_grade(68)[0], 'C')
        self.assertEqual(analytics.sus_grade(30)[0], 'F')

    def test_form_saves_response(self):
        data = {f'q{i}': 5 if i % 2 else 1 for i in range(1, 11)}
        r = self.client.post('/sus/', data)
        self.assertEqual(r.status_code, 200)
        self.assertEqual(SusResponse.objects.get().score, 100)

    def test_form_rejects_incomplete(self):
        self.client.post('/sus/', {'q1': 5})
        self.assertEqual(SusResponse.objects.count(), 0)


class MetricsTests(TestCase):
    def setUp(self):
        self.st = Student.objects.create(name='т')

    def ev(self, pv, kind, ms, variant='A', page='learn'):
        return Event(student=self.st, pv=pv, page=page, kind=kind, ms=ms, variant=variant)

    def test_tsr_time_and_errors(self):
        evs = [
            self.ev('a', 'pick', 1000), self.ev('a', 'locked', 2000), self.ev('a', 'pick', 3000), self.ev('a', 'generate_ok', 11000),
            self.ev('b', 'pick', 500), self.ev('b', 'not_found', 900), self.ev('b', 'generate_fail', 1500),
            self.ev('c', 'click', 100),                       # таңдау жоқ — тапсырма емес
            self.ev('d', 'pick', 0, page='gallery'),          # студия емес
        ]
        m = analytics.metrics(evs)
        self.assertEqual(m['tasks'], 2)
        self.assertEqual(m['tsr'], 50.0)
        self.assertEqual(m['tot_median'], 10.0)               # 11000 − 1000 мс
        self.assertEqual(m['errors'], 3)
        self.assertEqual(m['error_rate'], 50.0)               # 3 / (3 + 3 таңдау)

    def test_empty(self):
        m = analytics.metrics([])
        self.assertIsNone(m['tsr'])
        self.assertIsNone(m['error_rate'])

    def test_ab_needs_enough_data(self):
        evs = [self.ev('a', 'pick', 0), self.ev('a', 'generate_ok', 5000),
               self.ev('b', 'pick', 0, 'B'), self.ev('b', 'generate_ok', 4000, 'B')]
        r = analytics.ab_report(evs, [])
        self.assertIsNone(r['winner'])
        self.assertIn('аз', r['tsr_verdict'])

    def test_ab_detects_difference(self):
        evs = []
        for i in range(12):   # A: 12 тапсырманың 12-сі сәтті; B: 12-нің 2-і
            evs += [self.ev(f'a{i}', 'pick', 0), self.ev(f'a{i}', 'generate_ok', 5000)]
            evs += [self.ev(f'b{i}', 'pick', 0, 'B')] + ([self.ev(f'b{i}', 'generate_ok', 9000, 'B')] if i < 2 else [])
        r = analytics.ab_report(evs, [])
        self.assertLess(r['p_tsr'], 0.05)
        self.assertEqual(r['winner'], 'A')

    def test_analytics_pages_render(self):
        Event.objects.create(student=self.st, pv='x', page='learn', kind='click', x=.5, y=.5, target='t')
        for url in ('/teacher/analytics/', '/teacher/analytics/?page=create', '/usability/', '/sus/', '/kiosk/'):
            with mock.patch.object(tts, 'status', return_value={'ok': True, 'msg': 'ok'}):
                self.assertEqual(self.client.get(url).status_code, 200, url)


class EventApiTests(TestCase):
    def test_saves_and_sanitizes(self):
        r = post_json(self.client, '/api/events/', {'pv': 'abc', 'page': 'learn', 'events': [
            {'k': 'click', 't': 120, 'x': 0.4, 'y': 5, 'tg': '<b>карточка</b>'},
            {'k': 'hack'},                                    # белгісіз түр — тасталады
            {'k': 'pick', 't': 'abc', 'v': 'мысық:card'},      # қате сан — 0
        ]})
        self.assertEqual(r.json()['saved'], 2)
        c = Event.objects.get(kind='click')
        self.assertEqual(c.y, 1.0)                            # 0..1 аралығына қысылды
        self.assertNotIn('<', c.target)
        self.assertEqual(Event.objects.get(kind='pick').ms, 0)

    def test_requires_pv_and_json(self):
        self.assertEqual(post_json(self.client, '/api/events/', {'events': []}).status_code, 400)
        self.assertEqual(self.client.post('/api/events/', 'x', content_type='application/json').status_code, 400)


class SecurityTests(TestCase):
    def test_no_open_redirect(self):
        st = Student.objects.create(name='a')
        for nxt in ('https://evil.example/', '//evil.example/x'):
            r = self.client.post('/student/switch/', {'student': st.pk, 'next': nxt})
            self.assertEqual(r['Location'], '/', nxt)
        r = self.client.post('/student/switch/', {'student': st.pk, 'next': '/gallery/'})
        self.assertEqual(r['Location'], '/gallery/')

    def test_generate_garbage_stats_do_not_crash(self):
        with mock.patch.object(images, 'generate', side_effect=images.ImageError('x')):
            r = post_json(self.client, '/api/generate/', {
                'selection': {'who': 'ит', 'act': 'жүзеді'}, 'stats': {'seconds': 'abc', 'cards': [1], 'typed': 1e99}})
        self.assertEqual(r.status_code, 200)
        self.assertEqual(Artwork.objects.get().typed, 10_000)

    def test_generate_non_object_body(self):
        self.assertEqual(post_json(self.client, '/api/generate/', [1, 2]).status_code, 400)

    @override_settings(GENERATE_COOLDOWN=60)
    def test_generate_cooldown(self):
        body = {'selection': {'who': 'ит', 'act': 'жүзеді'}}
        with mock.patch.object(images, 'generate', side_effect=images.ImageError('x')):
            self.assertEqual(post_json(self.client, '/api/generate/', body).status_code, 200)
            self.assertEqual(post_json(self.client, '/api/generate/', body).status_code, 429)

    @override_settings(TEACHER_PIN='4321')
    def test_teacher_pin_gate(self):
        r = self.client.get('/teacher/')
        self.assertEqual(r.status_code, 302)
        self.assertIn('/teacher/unlock/', r['Location'])
        self.assertEqual(self.client.post('/student/reset/').status_code, 302)   # PIN-сіз өшіруге болмайды
        self.assertEqual(self.client.post('/teacher/unlock/', {'pin': '0000'}).status_code, 200)
        r = self.client.post('/teacher/unlock/', {'pin': '4321', 'next': '/teacher/analytics/'})
        self.assertEqual(r['Location'], '/teacher/analytics/')
        with mock.patch.object(tts, 'status', return_value={'ok': True, 'msg': 'ok'}):
            self.assertEqual(self.client.get('/teacher/').status_code, 200)

    @override_settings(TEACHER_PIN='4321')
    def test_pin_bruteforce_lockout(self):
        for _ in range(5):
            self.client.post('/teacher/unlock/', {'pin': 'x'})
        r = self.client.post('/teacher/unlock/', {'pin': '4321'})
        self.assertEqual(r.status_code, 200)                     # дұрыс PIN де бір минут қабылданбайды
        self.assertContains(r, 'Тым көп қате')

    @override_settings(TEACHER_PIN='')
    def test_no_pin_means_open(self):
        with mock.patch.object(tts, 'status', return_value={'ok': True, 'msg': 'ok'}):
            self.assertEqual(self.client.get('/teacher/').status_code, 200)


class GalleryTests(TestCase):
    def test_delete_only_own(self):
        self.client.get('/')
        mine = Student.objects.get()
        other = Student.objects.create(name='басқа')
        a = Artwork.objects.create(student=mine, sentence='s', prompt='p')
        b = Artwork.objects.create(student=other, sentence='s', prompt='p')
        self.assertEqual(self.client.post(f'/gallery/{b.pk}/delete/').status_code, 404)
        self.assertEqual(self.client.post(f'/gallery/{a.pk}/delete/').status_code, 302)
        self.assertEqual(Artwork.objects.count(), 1)


class DeviceTests(TestCase):
    def test_translit_and_wrap(self):
        self.assertEqual(device.translit('Мысық ғарышта ұшады.'), 'Mysyq garyshta ushady.')
        for line in device.lines('Кемпірқосақ түсті суретті мультфильм стилінде саламыз және тағы көп сөз'):
            self.assertLessEqual(len(line), device.LINE_WIDTH)
            self.assertTrue(line.isascii())

    def test_latest_endpoint(self):
        self.client.get('/')
        st = Student.objects.get()
        Artwork.objects.create(student=st, sentence='Мысық ұшады.', prompt='p', who='мысық', act='ұшады')
        d = self.client.get('/api/device/latest/').json()
        self.assertEqual(d['sentence'], 'Mysyq ushady.')
        self.assertEqual(d['words'][0], 'mysyq')
        self.assertEqual(len(d['words']), 5)

    def test_cards_endpoint_and_token(self):
        self.assertEqual(len(self.client.get('/api/device/cards/').json()['slots']), 5)
        with override_settings(DEVICE_TOKEN='k1'):
            self.assertEqual(self.client.get('/api/device/latest/').status_code, 403)
            self.assertEqual(self.client.get('/api/device/latest/?key=k1').status_code, 200)


class CliTests(TestCase):
    def run_cli(self, *args):
        out = StringIO()
        call_command('mnemo_cli', *args, stdout=out)
        return out.getvalue()

    def test_json_output(self):
        d = json.loads(self.run_cli('--who', 'мысық', '--where', 'ғарыш', '--act', 'ұшады', '--json'))
        self.assertEqual(d['sentence'], 'Мысық ғарышта ұшады.')
        self.assertTrue(d['prompt'].startswith('a cute cat flying'))

    def test_unknown_card_and_missing_required(self):
        from django.core.management.base import CommandError
        with self.assertRaises(CommandError):
            self.run_cli('--who', 'жоқ', '--act', 'ұшады')
        with self.assertRaises(CommandError):
            self.run_cli('--who', 'мысық', '--where', 'ғарыш')

    def test_list_and_stats(self):
        self.assertIn('мысық', self.run_cli('--list', 'who'))
        self.assertIn('TSR', self.run_cli('--stats'))


class KioskAndVariantTests(TestCase):
    def test_kiosk_hides_topbar_and_sets_flag(self):
        html = self.client.get('/kiosk/').content.decode()
        self.assertIn('MNEMO_KIOSK = true', html)
        self.assertNotIn('class="topbar"', html)
        self.assertIn('MNEMO_KIOSK = false', self.client.get('/learn/').content.decode())

    def test_variant_class_and_alternation(self):
        self.client.get('/')
        self.client.post('/student/add/', {'name': 'Б'})
        self.assertEqual(Student.objects.get(name='Б').variant, 'B')   # 1-оқушы A болды, 2-сі B
        self.assertIn('ab-B', self.client.get('/learn/').content.decode())
        self.client.post('/student/settings/', {'variant': 'A'})
        self.assertEqual(Student.objects.get(name='Б').variant, 'A')


class TTSFallbackTests(TestCase):
    @override_settings(ELEVENLABS_API_KEY='', EDGE_TTS_FALLBACK=True, MEDIA_ROOT='/tmp/mnemo_test_media')
    def test_edge_used_without_key(self):
        with mock.patch.object(tts, '_edge_generate', return_value=b'x' * 2000):
            r = self.client.get('/api/tts/', {'t': 'сәлем қазақша'})
        self.assertEqual(r.status_code, 200)
        self.assertIn('edge_', r.json()['url'])

    @override_settings(ELEVENLABS_API_KEY='', EDGE_TTS_FALLBACK=True)
    def test_edge_failure_gives_503(self):
        with mock.patch.object(tts, '_edge_generate', side_effect=tts.TTSUnavailable('x')):
            self.assertEqual(self.client.get('/api/tts/', {'t': 'жоқ мәтін'}).status_code, 503)
