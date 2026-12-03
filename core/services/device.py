"""Физикалық интерфейс (ESP32/STM32 + OLED) үшін ықшам деректер.

OLED-тің стандартты қаріптерінде қазақ әріптері жоқ, сондықтан мәтін латынша
транслитерацияланады және 21 символдық (128 px / 6 px) жолдарға бөлінеді.
"""
import textwrap

from .. import mnemonics

_TR = {
    'а': 'a', 'ә': 'a', 'б': 'b', 'в': 'v', 'г': 'g', 'ғ': 'g', 'д': 'd', 'е': 'e', 'ё': 'e', 'ж': 'zh',
    'з': 'z', 'и': 'i', 'й': 'i', 'к': 'k', 'қ': 'q', 'л': 'l', 'м': 'm', 'н': 'n', 'ң': 'n', 'о': 'o',
    'ө': 'o', 'п': 'p', 'р': 'r', 'с': 's', 'т': 't', 'у': 'u', 'ұ': 'u', 'ү': 'u', 'ф': 'f', 'х': 'h',
    'һ': 'h', 'ц': 'ts', 'ч': 'ch', 'ш': 'sh', 'щ': 'sh', 'ъ': '', 'ы': 'y', 'і': 'i', 'ь': '',
    'э': 'e', 'ю': 'yu', 'я': 'ya',
}
LINE_WIDTH = 21
MAX_LINES = 8  # 128x64, қаріп 6x8


def translit(text):
    out = []
    for ch in text:
        low = ch.lower()
        if low in _TR:
            t = _TR[low]
            out.append(t.upper() if ch != low and t else t)
        else:
            out.append(ch if ch.isascii() else '')
    return ''.join(out)


def lines(text):
    return textwrap.wrap(translit(text), LINE_WIDTH)[:MAX_LINES]


def cards_payload():
    """Энкодермен шарлау үшін: әр қадам → карточкалардың ASCII атаулары."""
    return [{'id': s['id'], 'name': translit(s['mascot_name']), 'color': s['color'],
             'cards': [{'k': c['k'], 'ascii': translit(c['k'])} for c in mnemonics.CARDS[s['id']]]}
            for s in mnemonics.SLOTS]


def artwork_payload(art, stars=0):
    sentence = art.sentence if art else ''
    sel = art.selection() if art else {}
    return {
        'id': art.pk if art else 0,
        'sentence': translit(sentence),
        'lines': lines(sentence),
        'words': [translit(sel.get(s, '')) for s in mnemonics.SLOT_IDS],
        'stars': stars,
    }
