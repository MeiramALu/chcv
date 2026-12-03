# Архитектура (9-апта)

**Сервер — Django MVT** (MVC-тің вариациясы): `models.py` — Model; `templates/` — Template (View); `views.py` — Controller рөлі.
Бизнес-логика UI-дан бөлек: `mnemonics.py` (сөйлем/сұраныс), `fuzzy.py` (іздеу), `analytics.py` (метрикалар), `services/` (сыртқы API).

**Клиент — Flux (бір бағытты ағын):**
```
View (батырма, перне, дауыс) ──dispatch(action)──▶ reducer(state, action) ──▶ store
        ▲                                                         │ subscribe
        └──────────── renderAll() ◀──────────────────────────────┤
                                  track() аналитика ◀────────────┘
```
- Күй (`sel`, `active`) тек `dispatch` арқылы өзгереді; reducer — таза функция (PICK, UNPICK, GO, CLEAR).
- Енгізу тәсілдері (карточка, жазу, дауыс, пернетақта, сканерлеу) бір `chooseCard/pick` әрекетіне келеді — UI бөлек, логика бір.
- Компоненттің өмірлік циклі: `renderAll()` әр action-нан кейін DOM-ды қайта салады (mount = бет жүктелуі, update = action, unmount = бет жабылуы → `flush()`).
- MVVM-мен салыстыру: `store.state` — ViewModel рөлін атқарады, байланыс (binding) қолмен `subscribe` арқылы; реактивті фреймворк (Vue/React) қосу қажет болса, reducer өзгеріссіз қалады.

**API:** `/api/suggest`, `/api/generate`, `/api/tts`, `/api/events`, `/api/device/*` — JSON; барлық POST CSRF-қорғалған.
