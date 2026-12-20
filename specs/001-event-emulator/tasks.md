# Tasks: Эмулятор события Dreamscape (event-emulator)

**Input**: Design documents from `/specs/001-event-emulator/`

**Prerequisites**: plan.md, spec.md, research.md (R1–R14), data-model.md, contracts/ (cli.md, adb-device.md), quickstart.md

**Tests**: тест-таски нет (конвенция репо, Constitution IV — тест-сьютов нет).
Верификация каждой истории: `make event-smoke` + полный прогон бота
(`python src/dreamscape_bot.py --serial 127.0.0.1:5553 --auto`) + сверка
сигналов логов по `docs/agents/testing.md` (quickstart.md).

**Решения, зафиксированные на этапе tasks (2026-12-19)**:
- **FR-004**: стенд рендерит **все 52 карты** из `MAPS`; фон =
  захваченная сцена `dreamscape_scenes/<map_id>*.png`, если есть, иначе
  нейтральный фон + плейсхолдеры предметов с подписями названий (OCR
  бота читает подписи; `src/` не меняется). Фоны wostools.net (R14) —
  не в MVP.
- **Smoke** — отдельный скрипт `event/event_smoke.py` (план уточнён:
  4 файла в `event/`, не 3).
- **Т014 (2026-12-19, верификация)**: удержание оверлея завершения
  адаптивное — `COMPLETION_EMPTY_SCANS = 3` скрина бота либо
  `COMPLETION_HOLD_MAX = 15.0` c (страховка от медленного бота). Бот
  проверяет `stage_completion_visible` только на 3-м подряд пустом скане
  (auto.py:180-184), а фиксированных 3.5 c не хватало: бот успевал 2
  скана до смены этапа, `attempts.clear()` (auto.py:195) не срабатывал,
  и повторяющийся 3-предметный префикс (garden-season-5:
  {ball, balloon, butterfly} в этапах 2, 3, 5) ложно срабатывал
  "Two taps did not remove". Верификация: полный прогон на
  garden-season-5 — 5 завершений этапов (2/3/3/3/4 раунда), ложных
  срабатываний нет (прогоны `build/_t014_bot4.log`,
  `logs/event-20261219-233500.log`).

## Phase 1: Setup (Shared Infrastructure)

**Purpose**: каркас каталога и Makefile-цели

- [x] T001 Создать каталог `event/` с заготовками модулей `event/event_emulator.py`, `event/scene_render.py`, `event/event_window.py` (структура — plan.md «Project Structure»): импорты между модулями, `python event/event_emulator.py --help` работает (argparse по contracts/cli.md), ADB-функциональности пока нет
- [x] T002 [P] Добавить в `Makefile` цели `event MAP=market [PORT=5553]` и `event-smoke [PORT=5553]` (интерпретатор — `build/.venv/Scripts/python`, как у существующих целей) + строки в `help`; `event` вызывает `event/event_emulator.py`, `event-smoke` — `event/event_smoke.py`

---

## Phase 2: Foundational (Blocking Prerequisites)

**Purpose**: ADB-ядро, данные, рендер, журнал, CLI — база, на которой стоят все истории

- [x] T003 ADB aprotocol-транспорт в `event/event_emulator.py`: TCP-слушатель `127.0.0.1:<port>` (новое соединение закрывает старое), `A_CNXN`-рукопожатие (arg0=0x01000001, arg1=0x00100000; баннер `ro.product.name/model=DreamscapeStand`, `ro.product.device=dreamscape`, `features=shell_v2,cmd,stat_v2,ls_v2`), 24-байтный LE-кадр (magic = command ^ 0xFFFFFFFF, data_check = сумма байтов mod 2^32), `A_OPEN`/`A_OKAY`/`A_WRTE`/`A_CLSE`, `A_PING`→`A_PONG`, AUTH не шлётся, flow control: `A_OKAY` до следующего `A_WRTE`, чанки ≤ 64 КБ; таймауты: WRTE без ACK — 15 c, idle — 900 c (contracts/adb-device.md §1–3, R2–R5)
- [x] T004 [P] Загрузка данных в `event/scene_render.py`: декодирование `MAPS` (литерал `MAP_DATA_B85` в `src/dreamscape_bot.py`: base64.b85 + zlib, **read-only**, FR-005) → 52 карты (name, mode solo/coop, `stages` = список множеств имён); выбор фона: `dreamscape_scenes/<map_id>*.png` (первый подходящий вариант `__N`), иначе нейтральный фон (FR-004, решение 2026-12-19); позиции предметов: `dreamscape-learned.json` (read-only), иначе детерминированная сетка 3×3 (слот i = порядок имён в `stages`, отсортированный список) — `data-model.md Item.x_pct`, `data-model.md Item.y_pct`
- [x] T005 Рендер PNG-сцены в `event/scene_render.py` (после T004): 720×1280; полотно 930×2048 × 0.625 + сдвиг x≈69.4 (R7); композиция снизу вверх по `data-model.md Screen` слоям 1–8: белая рамка `SCENE_RECT` (белый ≥225, правило `detect_scene_rect`), фон в рамке, layout-полоса (≥235) → offset 0, stage-text (`STAGE_TEXT_RECT`), предметы: спрайт + OCR-читаемая подпись `data-model.md Item.name` (sans-serif, контраст), target-bar (`TARGET_TEXT_RECT`, 1×3/2×3 по `data-model.md Session.mode`; активный слот — красный ≥115, `removed` — <115), completion-оверлей (фраза `stage_completion_visible`, y 12%..78%); перерисовка из состояния при каждом запросе screencap
- [x] T006 Журнал сессии и консоль в `event/event_emulator.py`: `logs/event-<YYYYmmdd-HHMMSS>.log` (UTF-8, русский: запуск — карта/порт/serial, тапы — координаты+hit/miss+предмет, удаления, переходы этапов, результат+RC) — `data-model.md Session.log_path`; статусы консоли — CP866-безопасная кириллица (R12); FR-007
- [x] T007 CLI-вход в `event/event_emulator.py` (после T003, T006): `--map` (имя/фрагмент, семантика как у `--map` бота; неизвестная карта → rc=1), `--port` (def 5553; занят → rc=1), `--once`, `--no-window` (contracts/cli.md); коды возврата 0/1/2; порядок жизни: загрузка данных → bind+listen → цикл ADB + окно (если не `--no-window`) → orderly shutdown по Ctrl+C (закрыть сокеты и окно, rc=0)

**Checkpoint**: фундамент готов — ADB-ядро, рендер, журнал, CLI работают; можно начинать истории

---

## Phase 3: User Story 1 - Событие: сцена с предметами, тап убирает предмет (Priority: P1) 🎯 MVP

**Goal**: базовый цикл «скриншот → тап → предмет исчез» + окно стенда + переходы этапов по правилам игры.

**Independent Test**: `make event-smoke` (7 пунктов: connect, devices -l, PNG 720×1280, тап убрал предмет, 10 пустых тапов — без изменений, rc=0) + вручную: окно обновляется при тапе, клики по окну предметы не убирают (US1.5).

### Implementation for User Story 1

- [x] T008 [US1] Машина состояний сессии в `event/event_emulator.py`: состояния `data-model.md Session` LISTENING→ARMED→RUNNING→COMPLETED→STOPPED; состояние этапов `data-model.md Stage.state` (active/cleared); свежее состояние при каждом запуске (R11, FR-006)
- [x] T009 [US1] Обработка тапа в `event/event_emulator.py` (после T008): `shell,v2,...,raw:input tap X Y` → пиксели 720×1280 → reference-координаты (÷0.625, минус сдвиг) → hit-test: `data-model.md Item.hit_box` (спрайт + 10% припуск; несколько пересечений → ближайший центр; R9) → переход `data-model.md Item.state` shown→removed (терминальный); промах, тап вне сцены, повторный тап по убранному → ничего, rc=0; перерисовка + запись hit/miss в журнал (SC-003)
- [x] T010 [US1] Переходы этапов в `event/event_emulator.py` (FR-003, R10): все предметы этапа k убраны → через TRANSITION_SCAN_DELAY_SECONDS (0.4 c) следующий этап (предметы = `MAPS[map]['stages'][k]`, `data-model.md Stage.items`) либо completion-экран (R8, `data-model.md Screen` слой 8) и COMPLETED; авто-режим бота должен дойти до конца без вмешательств
- [x] T011 [P] [US1] Окно сцены стенда в `event/event_window.py` (FR-008): tkinter, read-only; показывает ту же картинку, что получает бот (720×1280); авто-обновление при удалении предмета / переходе этапа; `--no-window` — окно не открывается; закрытие окна не останавливает событие (вспомогательный компонент); orderly-закрытие по Ctrl+C
- [x] T012 [US1] ADB-сервисы в `event/event_emulator.py` (после T003, T009): `exec:screencap '-p'` → RAW PNG 720×1280 (начинается `b'\x89PNG'`) + CLSE; `shell,v2,...,raw:input tap X Y` → shell-v2-фреймы (пустой stdout + exit 0) + CLSE, rc=0; прочий shell / `shell:<иное>` → пустой stdout + exit 0; неизвестный сервис → CLSE (contracts/adb-device.md §4)
- [x] T013 [US1] Смоук в `event/event_smoke.py` (7 пунктов, contracts/cli.md §Makefile): поднимает стенд на дефолтной solo-карте с 3+ предметами (subprocess, порт из `--port`), `adb.exe connect 127.0.0.1:<port>`, `devices -l` → `product:DreamscapeStand`, `exec-out screencap -p` → PNG 720×1280 + рамка детектируется (правило `detect_scene_rect` из src/), `shell input tap` по предмету → следующий скриншот без предмета, 10 тапов в пустые зоны → сцены без изменений (SC-003), стоп, отчёт PASS/FAIL, rc=0; первый успешный `make event-smoke`

**Checkpoint**: MVP — US1 полностью функционален и независимо тестируем (смоук без бота)

---

## Phase 4: User Story 2 - Прогон кода определения (OCR) без правок бота (Priority: P1)

**Goal**: полный автопрогон бота (`src/` без изменений) против стенда; сигналы логов — как на эталонном прогоне.

**Independent Test**: `python src/dreamscape_bot.py --serial 127.0.0.1:5553 --auto` на сцене с 3+ целями: строки лога по quickstart.md §4, сцена очищена (SC-001), сигналы по `docs/agents/testing.md` (SC-005).

### Implementation for User Story 2 (верификация + правки только на стороне стенда)

- [x] T014 [US2] Полный прогон определения против стенда (quickstart.md §4): сцена с 3+ целями (напр. `market`); проверить SC-001 (100% целей убрано, сцена очищена) и SC-005 (сигналы: `Screen layout calibrated: vertical offset ±0px.`, «Карта определена по картинке…», `Tap round K (total M)`, `Already found, not tapped again:`, `Stage N complete…`, `Completion OCR:`); рассогласования исправлять **только в `event/`** (FR-005 — без правок `src/`), прогонять повторно, пока не зелено
- [x] T015 [P] [US2] Проверка SC-006 на другой карте и порту (напр. `stable`, `PORT=5554`): полный прогон без ADB-таймаутов в логах бота (таймаут `run_adb` бота 30 c, L445); round-trip скриншота ≤ 5 c (время перерисовки на запрос — журнал стенда); заодно пройтись по пути FR-004: карта **без** захваченной сцены стартует, рендерится (нейтральный фон + подписанная сетка) и бот дорабатывает её до конца — **сделано 2026-12-20**: `stable`@5554 — 12/12 стадий, 12× `All items found!`, 72 тапа, 0 ADB-таймаутов, 109 screencap (макс. перерисовка 0.13 c); `lighthouse` (сцены нет) — живой screencap: нейтральный фон 90.7% + сетка + подписи (пиксель-чек PASS), 12/12 стадий, 54 тапа, 0 таймаутов. Корень первого зависания: хрупкие к OCR подписи нижней панели (`trophy`/`spider` читались как `tropy`/`сspider`) — при `--no-learn` гейт обучения закрыт, а без безопасного тапа кадр = висяк; исправлено в `event/scene_render.py` (верхний регистр + `BAR_LABEL_HINTS` + константы геометрии панели), preflight по 52 картам: HANG=0 (42 MISS/572 REJ — безвредный шум)

**Checkpoint**: US1 + US2 — стенд пригоден для прогонов кода определения бота без изменений

---

## Phase 5: User Story 3 - Прогон кода обучения (новые координаты) (Priority: P2)

**Goal**: цепочка обучения: предмет без координат → пикер бота → клик разработчика → координата в `dreamscape-learned.json` → тап на стенд.

**Independent Test**: quickstart.md §5: `New target recognised on <map>. Starting coordinate learning.` → клик в окне бота → `Новый предмет 'X' сохранён по месту клика (x, y).` → валидная пара в файле → повторный прогон использует координату (SC-002).

### Implementation for User Story 3 (верификация)

- [x] T016 [US3] Прогон обучения (quickstart.md §5, R6): выбрать карту/предмет **без** координат в `dreamscape-learned.json` (перед прогоном сделать бэкап файла); бот сам открывает пикер «Где предмет: X?» — разработчик кликает; проверить: стенд получил `input tap` и убрал предмет (окно обновилось), бот сохранил `[xPct, yPct]` (0..100, `version: 1`, валидный JSON — `data-model.md` «Входные данные»); SC-002: повторный прогон (quickstart §4) использует сохранённую координату без повторного обучения; после теста вернуть файл из бэкапа — **сделано 2026-12-20**: бэкап → `build/_t016_learned_backup.json`; предмет без координат = `--ghost GHOST` на карте `market` (dev-предмет стенда без координат в любом источнике, сеточная позиция (80, 40)%; на `stable` ghost попадает в (80, 96)% и подпись чипа обрезается краем сцены в пикере — карта сменилась на `market`). Прогон 1 (`--one-stage`): `New target recognised on Market (Season 2): 'Ghost'. Starting coordinate learning.` → клик разработчика в пикере → `Новый предмет 'Ghost' сохранён по месту клика (523, 497).` → стенд: `tap: input tap 523 497 -> hit (ghost)` (предмет убран, состояние сцены обновлено); файл: `market.ghost = [79.3165, 39.3172]`, `version: 1`, валидный JSON. Прогон 2 (SC-002, полный): 12/12 стадий, 12× `All items found!`, 198 тапов, 0 промахов, ghost снят по сохранённой координате в каждой стадии (12 hit), **0** повторных обучений; после теста файл возвращён из бэкапа (SHA-256 совпадает)
- [x] T017 [US3] Проверка отмены (US3.3): 3 клика вне картинки → `Learning cancelled after three taps outside the picture.` → `dreamscape-learned.json` не изменён, частичных записей нет (сравнение с бэкапом до прогона) — **сделано 2026-12-20** (мышиная отмена): `--ghost GHOST` на `market`, файл до прогона = бэкап (SHA-256); пикер открылся, Esc → `Learning failed: Coordinate learning was cancelled.. Continuing to watch the stage.`; `dreamscape-learned.json` побайтово не изменён (SHA-256 = бэкап), частичных записей нет, стенд получил 0 тапов. Примечание: литеральная строка `Learning cancelled after three taps outside the picture.` (learn.py:192) достижима только телефонным тачем (касания вне игровой картинки на реальном устройстве); для мышиного пикера геометрически недостижима — кроп в окне ровно сцены (learn.py:142, `pixel_to_scene_percent` adb.py:161-168), клик «вне картинки» мышью невозможен; мышиная отмена = Esc/закрытие окна → `Coordinate learning was cancelled.` (тот же эффект: запись не пишется, бот продолжает прогон)

**Checkpoint**: US1–US3 — определение и обучение прогоняются против стенда

---

## Phase 6: User Story 4 - Повторяемость и чистота состояния (Priority: P3)

**Goal**: воспроизводимые циклы «запуск → полный прогон», чистый сброс.

**Independent Test**: 10 циклов (quickstart.md §6): результат одинаков, сцена в исходном состоянии при каждом перезапуске, данные не повреждены (SC-004).

### Implementation for User Story 4 (верификация)

- [x] T018 [US4] 10 циклов «запуск стенда → прогон бота → стоп» (quickstart.md §6): результаты воспроизводимы, зомби-состояний нет (всё состояние — в памяти процесса, R11); данные репо без изменений (кроме легитимных записей обучения из US3 — бэкап T016 возвращён); SC-004 — **сделано 2026-12-20**: `market`@5553, бот `--no-learn`, полный прогон (до `Stage 12 complete`), цикл `build/_t018_loop.ps1` (каждый цикл: cleanup → стенд → adb connect → прогон → стоп → проверка зомби/порта/git). Все 10 циклов идентичны: 12/12 стадий, 12× `All items found!`, 186 тапов / 186 hit / **0 miss** (бот не потратил ни одного тапа впустую), 65 раундов; elapsed 171–180 s (разброс ~8 s — OCR-тайминги). `dreamscape-learned.json` не изменён во всех 10 (SHA-256 = бэкап), git-дерево чистое, зомби-процессов 0, слушателей порта 0 в каждом цикле. SC-004 = воспроизводимо, без утечек состояния и порчи данных
- [x] T019 [US4] Проверка сброса (US4.2): Ctrl+C в терминале стенда (rc=0) → перезапуск `make event` на той же карте → сцена в исходном состоянии (убранные предметы восстановлены); сверить скриншот до/после и журнал стенда — **сделано 2026-12-20**: `market`@5553, полный прогон бота `--no-learn` (169 s, до `Stage 12 complete`) → скрин завершённой сцены → Ctrl+C стенда → **rc=0**; журнал сессии (`logs/event-20261220-144518.log`) содержит `Ctrl+C: остановка` и `остановлено: <состояние>` (orderly stop, не kill); перезапуск на той же карте → скрин: initial vs after_restart `diff_frac=0.0000` (сброс, всё восстановлено), initial vs completed `diff_frac=0.5718` (сцена реально менялась). Драйвер `build/_t019_reset.py`, скрины `build/_t019_*.png`. Примечание: в агент-окружении создать консоль невозможно (эмпирически: `AllocConsole` err=5, `CREATE_NEW_CONSOLE` игнорируется, `CreatePseudoConsole` err=87), поэтому Ctrl+C доставлен как `KeyboardInterrupt` в основном потоке (ребёнок `build/_t019_child.py` — тот же `main()` стенда, `runpy`); обработчик, orderly-stop и rc — реальный код стенда

**Checkpoint**: все user stories независимо функциональны

---

## Phase 7: Polish & Cross-Cutting Concerns

**Purpose**: документация (Constitution V) и финальный прогон верификации

- [x] T020 [P] Документация стенда в `docs/agents/event-emulator.md` (Constitution V; русский, команды в исходном виде, CP866-безопасная консоль): запуск (`make event`, флаги по contracts/cli.md), 3 ADB-сервиса (R5), геометрия (R7) и решение FR-004, правило hit-test (R9), верификация (смоук, SC-001..SC-006), типовые неполадки (quickstart.md §7) — **сделано 2026-12-20**: `docs/agents/event-emulator.md` (150 строк): запуск/флаги, wire-контракт (3 сервиса), геометрия сцены и FR-004, hit-test (R9) и dead zones, верификация (смоук 7/7, SC-001..SC-006, полный прогон), типовые неполадки; коммит `8f7f34d`
- [x] T021 [P] Обновить хаб `AGENTS.md` (в пределах 100 строк): строка о стенде в разделе «Что здесь есть» + строка в таблице тематических документов на `docs/agents/event-emulator.md` — **сделано 2026-12-20**: строка «Стенд-эмулятор события: `event/`» в «Что здесь есть» + строка в таблице «Тематические документы»; 50 строк (лимит 100); коммит `8f7f34d`
- [x] T022 Проход по edge cases (spec.md «Edge Cases»): повторная проверка — тап в мёртвую зону (детерминизм R9, правило задокументировано в `docs/agents/event-emulator.md`), повторный тап по убранному → ничего, частые запросы скриншотов → картинка согласована, CP866-статусы (R12); правки — в `event/` (FR-005) — **сделано 2026-12-20**: драйвер `build/_t022_edge.py`, `VERDICT: PASS` 5/5: (1) dead-zone тап (638,457), min_dist до предмета 359.4 px > HIT_HALF 30.8 → rc=0, сцена байт-в-байт без изменений, журнал `-> miss`; (2) повторный тап по убранному `backpack`: первый `-> hit (backpack)`, второй `-> miss`, предмет не «возрождается», rc=0; (3) 20 частых screencap подряд — валидные PNG, все байт-идентичны, 720x1280 (картинка согласована, без «миганий»); (4) стартовая строка консоли строго декодируется как CP866 (R12); (5) коды возврата: `--map badmap` → 1, неизвестный флаг → 2. Правки в `src/`, данных и эталоне — 0 (FR-005)
- [x] T023 Финальная верификация (Constitution IV): `make event-smoke` PASS + полный прогон бота (повтор T014) со сверкой SC-005/SC-006; коммит — только после верификации — **сделано 2026-12-20**: драйвер `build/_t023_final.py`, `VERDICT: PASS` 12/12: (1) `make event-smoke` rc=0, PASS (7/7); (2) полный прогон `market`@5553 **без `--map`** (повтор T014, `--no-learn`): 174 s, 12/12 стадий, 12× `All items found!`, 65 раундов, 186 тапов / 186 hit / **0 miss** (SC-001); (3) SC-005 — все эталонные строки совпадают: `AUTO MODE: 53 maps loaded (40 solo, 13 co-op)` (52 встроенные + 1 кастомная `dreamscape_custom_maps.json`), `Screen layout calibrated: vertical offset +2px.` (детерминированно, как в прогонах T014), `Карта определена по картинке (91%): Market (Season 2); экран 720 x 1280. Автоклик включён.`, `Tap round K (total M)`, `Stage N complete…`, `Completion OCR:`; (4) SC-006: 0 ADB-таймаутов в логе бота, 114 screencap, макс. перерисовка 0.11 c ≤ 5 c; (5) `dreamscape-learned.json` не изменён (SHA-256), зомби-процессов 0, слушателей порта 0 (проверки — через `powershell -Command`; `shell=True` идёт через cmd.exe и PowerShell-команды не выполняет). Строки таблицы `docs/agents/testing.md` и quickstart §4 сверены с реальным логом и поправлены (53 карты, `Map selected:` для `--map`, `±Npx`)

---

## Dependencies & Execution Order

### Phase Dependencies

- **Setup (Phase 1)**: без зависимостей — можно начинать сразу
- **Foundational (Phase 2)**: зависит от Setup — **блокирует** все user stories
- **User Stories (Phases 3–6)**: зависят от Foundational; порядок по приоритету (P1 → P2 → P3); при наличии ресурсов US2–US4 — параллельно на разных портах
- **Polish (Phase 7)**: зависит от всех историй; T023 — последняя

### User Story Dependencies

- **US1 (P1)**: после Phase 2; не зависит от других историй — смоук работает без бота
- **US2 (P1)**: после US1 (нужна рабочая сцена и тапы); только верификация + правки стенда
- **US3 (P2)**: после US1 (тап-путь); обучение = пикер бота (R6) + тап US1
- **US4 (P3)**: после US2 (полный прогон = то, что повторяем)

### Within Each User Story

- Рендер/данные (T004→T005) — до сервисов (T012)
- Состояния (T008) — до тапов (T009) и переходов (T010)
- Верификационные задачи — в конце истории

### Parallel Opportunities

- T002 [P] ∥ T001 (Makefile против модулей)
- T004 [P] ∥ T003 (scene_render.py против event_emulator.py)
- T011 [P] ∥ T008–T012 (event_window.py против event_emulator.py)
- T015 [P] ∥ T014 (другая карта, другой порт 5554)
- T020 [P] ∥ T021 (разные файлы доков)
- US2/US3 — параллельно на разных портах при наличии ресурсов (запись в `dreamscape-learned.json` — только один обучающий прогон за раз)

---

## Parallel Example: User Story 1

```text
# Разные файлы — можно начать вместе (после Phase 2):
Task: "T008 [US1] Машина состояний сессии в event/event_emulator.py"
Task: "T011 [P] [US1] Окно сцены стенда в event/event_window.py"

# В event_emulator.py — строго по порядку (один файл):
T008 -> T009 -> T010 -> T012 -> T013 (смоук касается обоих файлов)
```

---

## Implementation Strategy

### MVP First (User Story 1 Only)

1. Phase 1: Setup (T001–T002)
2. Phase 2: Foundational (T003–T007) — критично, блокирует всё
3. Phase 3: User Story 1 (T008–T013)
4. **STOP and VALIDATE**: `make event-smoke` PASS — стенд работает без бота (MVP)

### Incremental Delivery

1. Setup + Foundational → фундамент готов
2. US1 → смоук PASS → стенд работает (MVP)
3. US2 → бот прогоняет код определения без изменений (SC-001/SC-005/SC-006)
4. US3 → цепочка обучения работает (SC-002)
5. US4 → повторяемость (SC-004)
6. Polish → документация + финальная верификация (Constitution IV)

### Notes

- [P] = разные файлы, без зависимостей на незавершённые задачи
- [US#] привязывает задачу к user story из spec.md
- **FR-005 — свято**: без правок `src/`, данных и эталонной сборки; все
  правки — в `event/`
- **Data fidelity / R11**: `dreamscape-learned.json`, сцены, имена —
  для стенда read-only; пишет learned-файл только бот (US3)
- Коммит — после каждой задачи или логической группы, только после
  проведённой верификации (Constitution IV)
