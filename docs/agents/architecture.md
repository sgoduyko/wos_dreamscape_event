# Архитектура

Все факты об эталонном `Dreamscape.exe` проверены по байт-коду (PyInstaller CArchive + PYZ, дизассемблирование на CPython 3.14.9); восстановленные исходники — в `src/` (см. `src/README.md`). Метод проверки — в конце. Факты о `src/` после feature 003 (2026-12-20, `cards/` — единый источник данных карт, конституция v2.0.0) сверены с текущими исходниками.

## Что в exe

`Dreamscape.exe` — PyInstaller-сборка (onedir, Python 3.14.9). Собственного кода — ровно два модуля:

| Модуль | Где в сборке | Задача |
|---|---|---|
| `dreamscape_bot` | PYZ-архив внутри exe | ядро: ADB, OCR, распознавание карт, тапы, заучивание |
| `dreamscape_app` | CArchive (вход `s`, raw marshal) | tkinter-GUI: окно 860×680, таблица эмуляторов, логи |

Всё в `_internal/` — сторонние бандлы (cv2, numpy, onnxruntime, rapidocr, shapely, pyclipper, PIL, yaml, tqdm, tcl/tk), не код приложения.

Доки модулей (восстановлены из байт-кода):
- `dreamscape_bot`: «Dreamscape Memory bot: Russian labels + automatic map detection by picture… Without --auto it only creates an annotated preview. With --auto it recognises the scene and taps targets continuously. If WoSTools has no coordinate for an item, the next manual touch teaches it.» Устаревшие упоминания «Python 3.12» и «WoSTools» — это бывшее название встроенной базы карт.
- `dreamscape_app`: «Dreamscape — window application for the Whiteout Survival Dreamscape bot. No console needed: choose BlueStacks, press Start, open a stage in the game.»

## База карт (MAPS)

В эталонном exe данные карт вшиты в константу `MAP_DATA_B85` — base85 (стандартный алфавит) поверх zlib-сжатого JSON. Точная формула декодирования (так делает `load_map_data`):

```python
maps = json.loads(zlib.decompress(base64.b85decode("".join(MAP_DATA_B85.split()))).decode())
```

- **52 карты: 40 solo + 12 co-op**, сезоны 2–5 (в каждом сезоне: 10 solo + 3 co-op). Полный список id — в `modules.md`.
- Запись карты: `id` (kebab-case), `name`, `season`, `coop`, `items` (dict: предмет → [x%, y%]), `stages` (группы предметов по стадиям; есть у 51 из 52 карт).
- Координаты — **проценты области сцены (0–100)**, не пиксели: `item_pixel` применяет их к `SCENE_RECT` (не ко всему экрану).
- `COORD_OVERRIDES` — dict `{map_id: {item: (x%, y%)}}` (22 карты / 42 координаты) — точечные правки, которые при импорте сливаются поверх встроенной БД. Пример: `garden-season-5 → camera (5.59, 90.03)` (встроенной БД координаты для `camera` не хватает).

> **В `src/` (и новых сборках из `make build`) база — `cards/`** (feature 003,
> 2026-12-20; конституция v2.0.0): папка на карту `cards/<id>/` =
> `metadata.json` (описание карты) + `cords/coords.json` (**единый** набор
> координат — в него при миграции смещены встроенная БД, `COORD_OVERRIDES`
> и `dreamscape-learned.json`) + `*.png` (картинки сцен, до 3 вариантов).
> `MAP_DATA_B85` и `COORD_OVERRIDES` в исходнике отсутствуют. Порядок карт —
> `metadata.order` (0–52, от него — номера `--map N` и нумерация
> `--list-maps`). Загружает `dreamscape_bot/maps.py` (`load_cards`) при
> старте; поиск: CWD → `sys._MEIPASS` (frozen, в onedir это `_internal/`) →
> папка рядом с exe → каталоги вокруг `__file__`. `cards/` отсутствует или
> карта битая — явная `DreamscapeError` со списком просмотренных путей /
> имен файлов, **без fallback** на старые файлы (FR-007). Схема полей —
> `specs/003-cards-single-source/data-model.md`, форматы — `modules.md`.

## Ключевые константы (значения проверены)

| Константа | Значение | Смысл |
|---|---|---|
| `REFERENCE_WIDTH` × `REFERENCE_HEIGHT` | 930 × 2048 | эталонный скриншот телефона, под который сделана БД |
| `SCENE_RECT` | (21, 224, 909, 1676) | область сцены на эталоне |
| `REFERENCE_SCENE_TOP_BORDER_Y` | 220 | верхняя граница сцены на эталоне (для калибровки) |
| `TARGET_TEXT_RECT` | (20, 1770, 910, 1885) | панель целей, solo |
| `COOP_TARGET_TEXT_RECT` | (20, 1665, 910, 1885) | панель целей, co-op (выше) |
| `STAGE_TEXT_RECT` | (0, 55, 520, 210) | номер стадии |
| `ACTIVE_BUTTON_RED_LIMIT` | 115 | слот «активен», если средний красный канал < 115 |
| `FAST_REC_MIN_CONFIDENCE` | 0.45 | минимальная уверенность OCR быстрого чтения слота |
| `TARGET_OCR_SCALE` | 2.0 | масштабирование панели перед OCR |
| `IMAGE_MATCH_MIN` / `IMAGE_MATCH_MARGIN` | 0.8 / 0.06 | мин. сходство сцены + запас над вторым кандидатом |
| `SCENE_CHANGE_LIMIT` | 0.55 | сходство с текущей картой упало ниже — «сцена сменилась» |
| `SIGNATURE_SIZE` | (60, 96) | размер сигнатуры сцены |
| `SCENE_REFS` | {} | референсы сцен в памяти (из PNG карт `cards/<id>/*.png`) |
| `POST_TAP_SETTLE_SECONDS` | 1.15 | ожидание после каждого тапа |
| `TRANSITION_SCAN_DELAY_SECONDS` | 0.4 | пауза между сканами в момент перехода |
| `STAGE_END_EMPTY_SCANS` | 6 | 6 пустых сканов подряд = стадия завершена |
| `MAX_REFS_PER_MAP` | 3 | не более 3 референсных скриншотов на карту |
| `LEARN_TOUCH_TIMEOUT_SECONDS` | 25.0 | тайм-аут ожидания касания при заучивании |
| `TAP_RANDOM_RANGE` | `None` по умолчанию | случайный доп. разброс тапа; задаётся `--tap-random MIN MAX` (мин 0.05) |
| `ALIASES` | 8 пар | синонимы (алиас → канон): motse→mouse, glass→broken glass, gift/present/present box→gift box, boat/sailing boat→sailboat, bird nest→bird's nest |
| `_RU_ENDINGS` | 34 окончания | для `ru_stem` — отсечение русских окончаний |

## Пайплайн авто-режима (`run_auto_mode`)

1. **Скриншот.** ADB `exec-out screencap -p` → PNG → `cv2.imdecode`.
2. **Калибровка вёрстки.** `detect_scene_rect` находит белую рамку сцены по четырём краям — единый преобразователь из эталона 930×2048 в текущий экран (документация функции: вёрстка BlueStacks 720×1280 не масштабирует X/Y независимо от эталона). `detect_layout_y_offset` — вертикальный сдвиг верхней границы относительно `REFERENCE_SCENE_TOP_BORDER_Y`. Лог: `Screen layout calibrated: vertical offset -46px`.
3. **Карта.** Кроп сцены → `scene_signature`: resize 60×96 (INTER_AREA) → GaussianBlur → BGR2LAB → вектор из средних/стд-отклонений каналов. `match_scene_by_image` сравнивает со всеми PNG карт `cards/<id>/*.png` (папка = id карты; варианты `<id>.png`, `<id>__2.png`, `<id>__3.png`, до `MAX_REFS_PER_MAP`=3): лучший счёт ≥ 0.8 и минимум на 0.06 выше второго. Лог: `Карта определена по картинке (NN%): <Сцена>; экран W x H. Автоклик включён.`
   - Фолбэк **по названиям предметов**: распознанные подписи сверяются с предметами каждой известной карты; если ровно одна карта имеет ≥2 совпадений — карта определена (лог: `Карта определена по названиям предметов: ...`).
   - Ничего не совпало → `ask_user_for_scene` (диалог GUI с фото и кандидатами или терминал): выбрать карту или создать `custom-N`.
4. **Цели.** `read_image_targets`: кроп панели (`TARGET_TEXT_RECT`, у co-op `COOP_...`) → `active_target_slots`: сетка 1×3 (solo) / 2×3 (co-op), слот активен, если средний красный канал < 115 → `fast_target_entries`: upscale ×2.0, RapidOCR `recognize_txt`, conf ≥ 0.45. Фолбэк — полный OCR панели (`extract_ocr_entries`) + частичные совпадения.
5. **Названия.** `match_targets`: индекс всех предметов (англ. имена + `ALIASES` + `dreamscape_ru_names.txt`), нормализация `normalise_en`, `cyrillize` (латинские lookalike-буквы → кириллица, только для целиком lookalike-слов), `ru_stem` (отсечение русских окончаний), difflib-fuzzy. Несопоставленное — `  Ignored OCR text: [...]`. Для тапа берётся только «надёжное» совпадение с качеством ≥ 0.82, а предметы из неактивных слотов пропускаются.
6. **Клики.** `item_pixel`: проценты → пиксели экрана (преобразователь вёрстки + калибровочный сдвиг). `tap_sequence`: `adb input tap`, задержка `--tap-delay` (дефолт 0.22 с, минимум 0.12) + случайный доп. разброс `TAP_RANDOM_RANGE`, после тапа settle 1.15 с. Лог раунда: `Tap round K (total M): a, b, c`. Проверка: цель не исчезла после двух тапов → `Two taps did not remove the target X. Opening coordinate correction.` (повторное заучивание координаты); три неудачных раунда подряд → сброс счётчика повторений с продолжением, без остановки.
7. **Стадия.** `read_stage_number`: OCR надписи в `STAGE_TEXT_RECT`, regex `(?:stage\s*)?\d+[-‐‑‒–—](\d+)` (ignorecase; варианты дефисов). Завершение: `stage_completion_visible` (экран «stage complete») или 6 пустых сканов подряд → `Stage N complete: M tap rounds. Waiting for the next stage...`, `  Completion OCR: [...]`.
8. **Защита и выход.** `--max-rounds` (дефолт 40, диапазон 1–100) — предел раундов тапов на стадию, затем сброс счётчика и продолжение; Ctrl+C / «Стоп» в GUI — `STOP_EVENT`. Смена сцены в процессе: сходство с текущей картой упало ниже 0.55 → `Сцена сменилась (… похожести). Определяю карту заново...`.

## Заучивание

- **Предмет** (`learn_item_coordinate`): нет координаты → бот спрашивает: «Откроется снимок сцены. Кликни мышью по предмету…» или «Ткни по предмету на телефоне…» (реальное касание через `getevent -pl`/`-l -t`, ABS_MT_POSITION_X/Y, тайм-аут 25 с). Касание вне игровой картинки → «Касание (x, y) вне игровой картинки. Попробуй ещё раз.»; **три таких касания → `Learning cancelled after three taps outside the picture.`** Сохранение: `save_learned_coordinate` → `cards/<id>/cords/coords.json` (атомарно, через `.tmp`; новый предмет добавляется в `metadata.items`, обновляются `stats.unified`/`stats.learned`) + предмет добавляется в `ALL_ITEMS`. Лог: `Новый предмет 'X' сохранён по месту клика (x, y).`
- **Карта** (`ask_user_for_scene` → `create_custom_map`): неизвестная сцена → папка `cards/custom-N/` (`metadata.json` + пустой `cords/coords.json`, `order` = max(order)+1) + `save_scene_ref` → `cards/custom-N/custom-N.png` (не более `MAX_REFS_PER_MAP`=3 PNG на карту).
- Отдельного файла «заученных координат» больше нет: все координаты (встроенная БД, overrides и заученные) живут в едином `cards/<id>/cords/coords.json`. Ключ — **сырая OCR-строка**.

## CLI (`dreamscape_bot.main`)

| Флаг | Значение (проверено) |
|---|---|
| позиц. `map_name` | короткое имя карты или номер (альтернатива `--map`) |
| `--serial` | ADB-serial эмулятора |
| `--lang ru\|en` | язык подписей, дефолт `ru` |
| `--image` | готовый скриншот вместо ADB (нельзя с `--auto`) |
| `--auto` | бесконечный цикл тапов до Ctrl+C |
| `--map HINT` | намёк на карту (номер/имя/фрагмент) |
| `--list-maps` | пронумерованный список карт и выход |
| `--debug` | сохранять OCR-кроп и аннотированный превью (медленнее) |
| `--full-ocr` | выключить быстрое чтение слотов, всегда полный OCR |
| `--timing` | тайминги скана/захвата/OCR/тапов по каждому раунду |
| `--no-learn` | не заучивать отсутствующие координаты — останавливаться |
| `--tap-delay` | 0.22, минимум 0.12 |
| `--tap-random MIN MAX` | случайная пауза между тапами, MIN ≥ 0.05 |
| `--max-rounds` | 40, диапазон 1–100 |
| `--one-stage` | успешно выйти после одной стадии |

Без `--auto` — одноразовая проверка: скриншот, калибровка, OCR, `dreamscape-preview.png` и `TEST PASSED: scene and three targets found. No taps were sent to the phone.` / `TEST NOT PASSED: fewer than three targets were recognised...`.

## GUI (`dreamscape_app`)

- Окно 860×680 («Dreamscape бот», иконка `dreamscape.ico`); каталог данных — папка exe (`app_dir` через `sys.frozen`).
- **Таблица эмуляторов** (Treeview): «Найти» → `find_instances`: `adb start-server`, `connect 127.0.0.1:<порт>`, `devices`, `settings get secure android_id` (для читаемых имён); глубокий поиск — сканирование портов 5555–5636 (`tcp_open`), «до минуты». Порты читаются из `C:\ProgramData\BlueStacks_nxt\bluestacks.conf` (+`_cn`) regex'ом `adb_port="(\d+)"`.
- Настройки `dreamscape_settings.json`: `lang` (ru/Русский, en/English), `pause_min`/`pause_max` + `random_pause` (случайная пауза между тапами), `unchecked` (serial'ы без галочки; восстанавливаются при «Найти»).
- **«▶ Старт»**: на каждый отмеченный эмулятор — поток `Worker` (`_run_worker`): GUI **импортирует `dreamscape_bot` в свой процесс** и запускает его логику в потоке; лог — `logs/<дата>_<время>_<serial>_app.log`; артефакты `live-*.png`, `targets-*.png`, `preview-*.png`; при ошибке — `ОШИБКА: … Повтор через 2 секунды…`; «■ Стоп» — `STOP_EVENT` через `_StopProxy`.
- **Поток вывода**: `ThreadRouter` подменяет `sys.stdout` — каждая строка print'а бота уходит в лог своего эмулятора. `_patch_bot_subprocess` прячет консольные окна adb (`CREATE_NO_WINDOW`).
- **Диалоги** (`_install_bot_hooks` вешает хуки бота): `pick_point` — окно заучивания (клик по предмету); `pick_scene` — «какая это карта?»: фото текущего экрана + кандидаты с «✔ совпало подписей: N», кнопка «➕ Это новая карта — бот будет учиться» и «Пропустить»; `pick_label` — «какой предмет показать?» (кнопка «Показать предмет вручную»).
- **Статусы в таблице** (`write_log`/`_update_worker` по строкам лога): `Карта определена` → «работает» (имя карты regex'ом `:\s(.+?);`), `Stage … complete` → «этап пройден, жду следующий», `Tap round` → «нажимает», `Жду экран` → «жду этап», `Сцена сменилась` → «новая сцена», `Не знаю где` → «нужно показать предмет!», `ОШИБКА` → «ошибка, повтор». Из лога фильтруется шум RapidOCR (`[RapidOCR]`, `text detection result is empty`, `Logging error`, `AttributeError: 'NoneType'`).

## Поток данных (сводка)

```
adb screencap → рамка сцены (detect_scene_rect) + вертикальная калибровка (offset px)
  → карта: сигнатура 60×96 vs PNG карт cards/<id>/ (≥0.8, запас 0.06)
           | фолбэк: совпадения подписей предметов | иначе: диалог / custom-N
  → цели: панель 1×3 (solo) / 2×3 (co-op); активные слоты (красный < 115)
           → OCR ×2.0, conf ≥ 0.45 → fuzzy-сопоставление (EN + ALIASES + RU-словарь,
             cyrillize, ru_stem), надёжное совпадение ≥ 0.82
  → координата: cards/<id>/cords/coords.json (проценты области сцены) → пиксели (вёрстка + offset)
           → adb input tap (delay 0.22 + разброс, settle 1.15 с)
           → проверка: 2 тапа → коррекция; 3 раунда → сброс счётчика
  → стадия: read_stage_number; завершение = экран complete или 6 пустых сканов
```

## Как проверялось (метод)

- Чтение exe только для чтения: PyInstaller-куки в конце файла (`archive_start=369664`), CArchive (13 записей, тип `s` — raw marshal), PYZ на смещении 423848 (1210 модулей, свои — только `dreamscape_bot`; `dreamscape_app` — отдельная запись CArchive).
- Разбор на CPython 3.14.9 (`uv`), совпадающем со сборкой (`python314.dll`): `marshal` + `dis`. Топ-уровневые константы восстановлены статическим прогонем байт-кода мини-стек-машиной + точечными `dis`-окнами; база карт декодирована формулой `load_map_data` и сверена с фактическими данными (тогдашние файлы `dreamscape_scenes/`, `dreamscape_custom_maps.json`, `dreamscape-learned.json` — легаси, в репо остаются только для эталонного exe).
