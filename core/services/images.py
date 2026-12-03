"""Графикалық ЖИ-генератор.

Әдепкі провайдер — Pollinations.ai (Flux моделі): тегін, кілтсіз, сервер арқылы
шақырылады. Нәтиже media/art/ ішіне сақталады, сондықтан галерея сыртқы
сервиске тәуелді емес. Жаңа провайдер қосу үшін PROVIDERS-ке функция тіркеңіз.
"""
import logging
import re
import threading
import time
from urllib.parse import quote

import requests
from django.conf import settings

log = logging.getLogger(__name__)


class ImageError(Exception):
    pass


# Кілтсіз тарифте Pollinations бір IP-ге 45 секундта 1 суретке рұқсат етеді (HTTP 402 FREE_LIMIT).
# Сондықтан сұраныстарды кезекке қойып, лимит біткенше күтеміз; кілт (POLLINATIONS_TOKEN) болса — шектеу жоқ.
FREE_GAP = 46
_lock = threading.Lock()
_next_ok = 0.0
_RETRY = re.compile(r'[Rr]etry after (\d+)')


def _pollinations(prompt, seed):
    global _next_ok
    if settings.POLLINATIONS_TOKEN:
        return _pollinations_request(prompt, seed, time.monotonic() + settings.IMAGE_TIMEOUT)
    deadline = time.monotonic() + settings.IMAGE_TIMEOUT
    with _lock:
        wait = _next_ok - time.monotonic()
        if wait > 0:
            if wait > deadline - time.monotonic() - 20:
                raise ImageError(f'тегін лимит: {int(wait)} секундтан кейін қайталаңыз')
            time.sleep(wait)
        try:
            return _pollinations_request(prompt, seed, deadline)
        finally:
            _next_ok = time.monotonic() + FREE_GAP


def _pollinations_request(prompt, seed, deadline):
    url = f"https://image.pollinations.ai/prompt/{quote(prompt, safe='')}"
    params = {'width': settings.IMAGE_SIZE, 'height': settings.IMAGE_SIZE, 'seed': seed,
              'model': settings.POLLINATIONS_MODEL, 'nologo': 'true', 'safe': 'true', 'private': 'true'}
    headers = {'Authorization': f'Bearer {settings.POLLINATIONS_TOKEN}'} if settings.POLLINATIONS_TOKEN else {}
    last = 'белгісіз қате'
    attempt = fails = 0
    while fails < 3:
        attempt += 1
        left = deadline - time.monotonic()
        if left < 5:
            break
        try:
            r = requests.get(url, params=params, headers=headers, timeout=left)
        except requests.RequestException as e:
            last = f'желі қатесі: {e}'
        else:
            if r.status_code == 200 and r.headers.get('content-type', '').startswith('image'):
                return r.content
            last = f'HTTP {r.status_code}'
            m = _RETRY.search(r.text) if r.status_code in (402, 429, 503) else None
            if m:   # лимит: айтылған уақытқа дейін күтеміз
                last = 'тегін лимит (45 с-та 1 сурет)' if r.status_code == 402 else f'HTTP {r.status_code}, сервис бос емес'
                pause = int(m.group(1)) + 2
                if pause > deadline - time.monotonic() - 5:
                    break
                time.sleep(pause)
                continue
        fails += 1
        log.warning('Pollinations %s (әрекет %s)', last, attempt)
        time.sleep(min(4 * (attempt + 1), max(0, deadline - time.monotonic() - 5)))
    raise ImageError(last)


def _none(prompt, seed):
    raise ImageError('генератор өшірулі (IMAGE_PROVIDER=none)')


PROVIDERS = {'pollinations': _pollinations, 'none': _none}


def generate(prompt, seed):
    """JPEG байттарын қайтарады немесе ImageError шығарады."""
    provider = PROVIDERS.get(settings.IMAGE_PROVIDER)
    if not provider:
        raise ImageError(f'белгісіз провайдер: {settings.IMAGE_PROVIDER}')
    return provider(prompt, seed)
