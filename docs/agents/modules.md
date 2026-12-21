# Модули и форматы файлов

## Состав пакированной сборки

| Путь | Что это |
|---|---|
| `Dreamscape.exe` | Само приложение: два встроенных модуля — `dreamscape_bot` (ядро: ADB, OCR, распознавание карт, тапы, заучивание; лежит в PYZ-архиве exe) и `dreamscape_app` (tkinter-GUI; запись CArchive). Детали — в `docs/agents/architecture.md` |
| `adb.exe`, `AdbWinApi.dll`, `AdbWinUsbApi.dll` | ADB-клиент для эмуляторов (бандл) |
| `_internal/` | Зависимости PyInstaller (onedir): Python 3.14.9 (`python314.dll`), cv2, numpy, onnxruntime, rapidocr, shapely, pyclipper, PIL, yaml, tqdm, tcl/tk. В новых сборках из `src/` — плюс `cards/` (база карт, см. ниже) |
| `cards/` | **Единый источник данных карт** (feature 003, 2026-12-20): папка на карту `cards/<id>/` = `metadata.json` + `cords/coords.json` (единый набор координат) + `*.png` (картинки сцен, до 3). Читает и пишет `src/` (бот, GUI, админ-панель, стенд) |
| `dreamscape-learned.json`, `dreamscape_custom_maps.json`, `dreamscape_scenes/` | **Легаси** — читает/пишет эталонный `Dreamscape.exe` (заученные координаты, кастомные карты, референсы сцен). `src/` и новые сборки не используют |
| `dreamscape_maps/` | **Легаси** — декодированный экспорт встроенной базы `MAP_DATA_B85` (`index.json` + `<id>/scene.json` + `stage-NN.json`). exe из диска не читает (база вшита), `src/` читает `cards/`. Удаление легаси-файлов — отдельный шаг после верификации (конституция I) |
| `logs/` | Логи работы, по одному на сессию эмулятора |

Всё из первой таблицы — артефакты сборки: менять нельзя. Пересборка из `src/` возможна (`make build`, см. `build/README.md`), но эталонный `Dreamscape.exe` в репо не перезаписывается.

## Файлы данных (основная рабочая область)

### `dreamscape-learned.json` (легаси — эталонный `Dreamscape.exe`)
```json
{ "version": 1, "maps": { "<mapId>": { "<сырой OCR-текст>": [xPct, yPct] } } }
```
- Ключи предметов — **сырые OCR-строки**: микс ru/en, опечатки распознавания («btbtes», «ba3a», «luна» с кирилл. «а», «hacoc»). Один предмет может встречаться в двух языковых формах («first aid kit» / «аптечка»).
- `xPct`, `yPct` — проценты области сцены (не пиксели, не всего экрана).
- Читает/пишет только эталонный exe. В `src/` (feature 003) эти координаты уже смещены в `cards/<id>/cords/coords.json`; бот из `src/` новые заученные координаты пишет туда же. При ручной правке — сверять по смыслу с `coords.json` той же карты.

### `dreamscape_settings.json`
```json
{ "lang": "ru", "pause_min": 0.5, "pause_max": 0.9, "random_pause": true, "unchecked": [] }
```
- `lang`: `ru` | `en` — язык бота (язык игры тоже должен соответствовать).
- `pause_min`/`pause_max` (сек) + `random_pause` — случайная пауза между кликами.
- `unchecked` — serial'ы эмуляторов, у которых в GUI снята галочка; бот восстанавливает снимки галочек по этому списку при «Найти» (проверено по байт-коду).

### `dreamscape_profiles.json`
```json
{ "<id эмулятора>": "отображаемое имя" }
```
id: `127.0.0.1:5555` или hex-хэш (`080e956b7b87fbfc`). Имена показываются в таблице GUI.

### `dreamscape_custom_maps.json` (легаси — эталонный `Dreamscape.exe`)
```json
[ { "id": "custom-1", "name": "Новая карта 1" } ]
```
Кастомные карты, созданные пользователем; id совпадает с именем сцены и ключом в learned.json. В `src/` кастомные карты — это папки `cards/custom-N/` (`origin: "custom"` в `metadata.json`), отдельного файла нет.

### `dreamscape_ru_names.txt`
- UTF-8, ~630 строк. Формат строк: `english name = русское название; синоним 2; ...` (разделитель синонимов — `;`).
- Строки с `#` — комментарии; первые 5 строк — заголовок с описанием формата.
- Словарь англ.→рус. названий предметов, по которому сопоставляется OCR-текст.

### `dreamscape_scenes/*.png` (легаси — эталонный `Dreamscape.exe`)
- Имя файла = id карты (`market.png`); варианты одного скрина — `__2`, `__3` (`market__2.png`).
- Используется эталонным exe для распознавания «на какой карте мы» по сходству. В `src/` картинки сцен лежат в папках карт `cards/<id>/*.png` (то же именование).

### `logs/<дата>_<время>_<эмулятор>_app.log`
- UTF-8; формат строк — см. `docs/agents/testing.md`.

## База карт (52 базовые, проверено по байт-коду)

В эталонном `Dreamscape.exe` база вшита в код (`MAP_DATA_B85`); в `src/` и
новых сборках — `cards/` в корне репо (в onedir-сборке попадает в
`_internal/cards/`; порядок поиска CWD → `sys._MEIPASS` → папка exe →
каталоги вокруг `__file__` — в `docs/agents/architecture.md`). 40 solo +
12 co-op, сезоны 2–5 (в каждом сезоне 10 solo + 3 co-op); порядок карт —
`metadata.order` (0–52). Идентификаторы:

| Сезон | Solo | Co-op |
|---|---|---|
| 5 | `garden-season-5`, `windmill-season-5`, `hangar-season-5`, `farmhouse-season-5`, `kitchen-season-5`, `city-hall-season-5`, `hospital-season-5`, `bedroom-season-5`, `court-season-5`, `mine-season-5` | `dock`, `inn-season-5`, `cafes` |
| 4 | `winter-garden`, `lighthouse`, `reading-room`, `docks`, `dining-car`, `chinese-temple`, `snow-lodge`, `amusement-park`, `repair-shop`, `ferris-wheel` | `ocean-paradise`, `luminari-citadel-day-2`, `conquering-sword-day-1` |
| 3 | `bandstand`, `aquarium`, `museum`, `terminal`, `courtyard`, `garage`, `classroom`, `ship-deck`, `attic`, `mansion` | `fishing-hut`, `tree-of-life`, `greenhouse` |
| 2 | `barracks`, `workshop`, `arena`, `ballroom`, `square`, `forge`, `stable`, `market`, `outpost`, `office` | `monument`, `enlistment-office`, `command-center` |

- Карта = папка `cards/<id>/`:
  - `metadata.json` — `id`, `name`, `season`, `coop`, `origin` (`base`|`custom`), `order` (0–52, порядок карт — номера `--map N` и нумерация `--list-maps`), `images` (PNG сцен), `stages` (группы предметов по стадиям, со ссылкой на файл стадии; есть у 51 из 52), `items` (все предметы карты **явно**, не как объединение стадий — у `greenhouse` 0 стадий, но есть предметы), `items_without_coords`, `stats`, `conflicts`, `merged_aliases`, `review`, `generated`;
  - `cords/coords.json` — **единый набор координат**: `{"<предмет>": [xPct, yPct]}` — проценты области сцены (`SCENE_RECT`);
  - `*.png` — картинки сцен (`<id>.png`, `<id>__2.png`, `<id>__3.png`, не более 3).
- `COORD_OVERRIDES` в `src/` отсутствует: те 42 точечные правки (22 карты), как и встроенная БД и `dreamscape-learned.json`, при миграции (feature 003) смещены в `cards/`.
- Легаси-раскладка `dreamscape_maps/` (`index.json` + `<id>/scene.json` + `<id>/stage-NN.json`) остаётся в репо только для эталонного exe; `src/` её не читает.
- В эталонном exe данные вшиты как `MAP_DATA_B85` (base85 поверх zlib-JSON) — формула декодирования и полный состав — в `docs/agents/architecture.md`.

## Конвенции текста

- Все текстовые файлы — UTF-8 (`.editorconfig`: `charset = utf-8`, `end_of_line = lf`). Консоль Windows может показывать кириллицу криво — это кодпейдж консоли, не битые файлы.
- Файлы `cards/` фактически CRLF без BOM (бот пишет их в text-режиме Windows; `.editorconfig` формально задаёт LF). Бот читает JSON как `utf-8-sig` — терпимо к BOM; новые правки делать в том же виде (CRLF, без BOM).
- `.gitattributes` содержит чужие правила для `*.svelte` (скопированы из другого проекта) — не нести их в новые файлы.
