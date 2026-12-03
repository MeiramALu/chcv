import json

from django.db import models

from .mnemonics import SLOT_IDS, resolve, sentence_segments, SLOT_BY_ID


class Student(models.Model):
    name = models.CharField('Аты', max_length=60)
    created = models.DateTimeField('Қосылған уақыты', auto_now_add=True)
    stars = models.PositiveIntegerField('Ұпай', default=0)

    # бейімдеу баптаулары (мұғалім әр оқушыға бөлек қояды)
    syllables = models.BooleanField('Сөзді буынға бөлу', default=True)
    first_letter = models.BooleanField('Бірінші әріпті түспен белгілеу', default=True)
    auto_speak = models.BooleanField('Таңдалған сөзді дауыстап оқу', default=True)
    big_font = models.BooleanField('Үлкен қаріп және кең аралық', default=False)
    rate = models.FloatField('Оқу жылдамдығы', default=0.9)

    # A/B тест: интерфейс нұсқасы (A — негізгі, B — ірі карточкалар)
    VARIANTS = [('A', 'A — негізгі'), ('B', 'B — ірі карточкалар')]
    variant = models.CharField('A/B нұсқа', max_length=1, choices=VARIANTS, default='A')

    SETTINGS =('syllables', 'first_letter', 'auto_speak', 'big_font', 'rate')

    class Meta:
        verbose_name = 'Оқушы'
        verbose_name_plural = 'Оқушылар'
        ordering = ['name']

    def __str__(self):
        return self.name

    def settings_dict(self):
        return {k: getattr(self, k) for k in self.SETTINGS}


class Artwork(models.Model):
    MODES = [('learn', 'Үйрену'), ('create', 'Еркін')]

    student = models.ForeignKey(Student, on_delete=models.CASCADE, related_name='artworks', verbose_name='Оқушы')
    created = models.DateTimeField('Уақыты', auto_now_add=True)
    mode = models.CharField('Режим', max_length=10, choices=MODES, default='create')

    who = models.CharField('Кім?', max_length=40, blank=True)
    where = models.CharField('Қайда?', max_length=40, blank=True)
    act = models.CharField('Не істейді?', max_length=40, blank=True)
    look = models.CharField('Қандай?', max_length=40, blank=True)
    style = models.CharField('Қалай?', max_length=40, blank=True)

    sentence = models.CharField('Сөйлем', max_length=300)
    prompt = models.TextField('Генераторға сұраныс')
    seed = models.PositiveIntegerField(default=0)
    image = models.FileField('Сурет', upload_to='art/%Y/%m/', blank=True)
    ok = models.BooleanField('Генератор сәтті', default=False)

    # сессия метрикасы — мұғалім панелі үшін
    seconds = models.PositiveIntegerField('Құрау уақыты, с', default=0)
    cards = models.PositiveIntegerField('Карточкамен таңдау', default=0)
    typed = models.PositiveIntegerField('Жазып енгізу', default=0)
    fixes = models.PositiveIntegerField('Түзетілген сөз', default=0)
    voice = models.PositiveIntegerField('Дауыспен енгізу', default=0)
    hints = models.PositiveIntegerField('Көмек тыңдау', default=0)

    class Meta:
        verbose_name = 'Сурет'
        verbose_name_plural = 'Суреттер'
        ordering = ['-created']

    def __str__(self):
        return self.sentence

    def selection(self):
        return {sid: getattr(self, sid) for sid in SLOT_IDS if getattr(self, sid)}

    def segments(self):
        out = []
        for s in sentence_segments(resolve(self.selection())):
            slot = SLOT_BY_ID.get(s['slot'])
            out.append({**s, 'color': slot['color'] if slot else '', 'soft': slot['soft'] if slot else ''})
        return out

    def emojis(self):
        return {sid: c['e'] for sid, c in resolve(self.selection()).items()}

    def emojis_json(self):
        return json.dumps(self.emojis(), ensure_ascii=False)


class Event(models.Model):
    """Қолданушы әрекетінің журналы: клик (heatmap), таңдау, қате, генерация.
    Бір бет ашылуы = бір `pv` (page view); бір `pv` ішіндегі жұмыс = бір тапсырма."""
    student = models.ForeignKey(Student, on_delete=models.CASCADE, related_name='events', verbose_name='Оқушы')
    created = models.DateTimeField('Уақыты', auto_now_add=True)
    pv = models.CharField('Бет ашылу ID', max_length=24, db_index=True)
    page = models.CharField('Бет', max_length=20)
    variant = models.CharField('A/B нұсқа', max_length=1, default='A')
    kind = models.CharField('Түрі', max_length=20, db_index=True)
    ms = models.PositiveIntegerField('Бет ашылғаннан бергі мс', default=0)
    x = models.FloatField('X (0..1)', null=True, blank=True)
    y = models.FloatField('Y (0..1)', null=True, blank=True)
    target = models.CharField('Нысана', max_length=60, blank=True)
    value = models.CharField('Мән', max_length=120, blank=True)

    class Meta:
        verbose_name = 'Оқиға'
        verbose_name_plural = 'Оқиғалар'
        ordering = ['-created', '-id']

    def __str__(self):
        return f'{self.page}:{self.kind} {self.target}'


class SusResponse(models.Model):
    """System Usability Scale: 10 сұрақ, әрқайсысы 1–5."""
    student = models.ForeignKey(Student, on_delete=models.CASCADE, related_name='sus', verbose_name='Оқушы')
    created = models.DateTimeField('Уақыты', auto_now_add=True)
    variant = models.CharField('A/B нұсқа', max_length=1, default='A')
    answers = models.JSONField('Жауаптар')
    score = models.FloatField('SUS ұпайы')
    respondent = models.CharField('Респондент', max_length=60, blank=True)

    class Meta:
        verbose_name = 'SUS сауалнама'
        verbose_name_plural = 'SUS сауалнамалар'
        ordering = ['-created']

    def __str__(self):
        return f'SUS {self.score:g} ({self.student})'
