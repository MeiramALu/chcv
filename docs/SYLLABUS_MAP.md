# Силлабус бойынша мүмкіндіктер картасы (9–15-апта)

| Апта | Тақырып | Іске асырылуы | Файлдар |
|------|---------|---------------|---------|
| 9 | UI архитектурасы, MVC/MVVM, Flux | Django MVT (сервер) + Flux-тәрізді бір бағытты күй клиентте: action → reducer → store → render/аналитика | `core/static/core/common.js` (`createStore`), `studio.js`, [ARCHITECTURE.md](ARCHITECTURE.md) |
| 10 | Physical UI, IoT, OLED | ESP32 + OLED 128×64 соңғы сөйлемді көрсетеді; транслитерация, 21 символдық жолдар | `hardware/`, `core/services/device.py`, `/api/device/*` |
| 11 | CLI, API, Kiosk | `mnemo_cli` (интерактивті + скрипттік, JSON, шығу кодтары); REST API; киоск режимі (`/kiosk/`, ірі нысаналар, 45 с әрекетсіздіктен кейін автоматты тазалау) | `core/management/commands/mnemo_cli.py`, `urls.py`, `studio.js` |
| 12 | Эвристикалық аудит, Cognitive Walkthrough, Severity | Нильсеннің 10 эвристикасы бойынша аудит (олқылықтар + түзетулер), когнитивті шолу | `core/usability.py`, `/usability/` |
| 13 | Тестілеу, TSR/ToT/Error Rate, SUS | Автоматты метрикалар, SUS сауалнама (10 сұрақ, 0–100, баға) | `core/analytics.py`, `/sus/`, `/teacher/analytics/`, [TEST_PLAN.md](TEST_PLAN.md) |
| 14 | Heatmap, сессия журналы, A/B | Клик heatmap, `Event` журналы, A/B (A — негізгі, B — ірі карточкалар + бекітілген батырма), z-тест және Welch | `core/models.py` (`Event`), `analytics.html`, `style.css` (`ab-B`) |
| 15 | Next-Gen UI: VUI, NUI, BCI | Дауыс командалары («сурет сал», «келесі»…), пернетақта, **сканерлеу режимі** (бір түймемен енгізу — BCI/switch-access үлгісі) | `studio.js` |

Қосымша түзетулер: ересектер қақпасы (`TEACHER_PIN`), ашық redirect жабылды, кіріс деректері валидациясы, генерация cooldown, TTS жиілік шегі, суретті өшіру/жүктеу.
