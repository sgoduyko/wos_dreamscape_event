# Модули и форматы файлов

## Состав пакированной сборки

| Путь | Что это |
|---|---|
| `Dreamscape.exe` | Само приложение: два встроенных модуля — `dreamscape_bot` (ядро: ADB, OCR, распознавание карт, тапы, заучивание; лежит в PYZ-архиве exe) и `dreamscape_app` (tkinter-GUI; запись CArchive). Детали — в `docs/agents/architecture.md` |
| `adb.exe`, `AdbWinApi.dll`, `AdbWinUsbApi.dll` | ADB-клиент для эмуляторов (бандл) |
| `_internal/` | Зависимости PyInstaller (onedir): Python 3.14.9 (`python314.dll`), cv2, numpy, onnxruntime, rapidocr, shapely, pyclipper, PIL, yaml, tqdm, tcl/tk. В новых сборках из `src/` — плюс `dreamscape_maps/` (база карт, см. ниже) |
| `dreamscape_scenes/` | Референсные скриншоты карт (PNG) |
| `logs/` | Логи работы, по одному на сессию эмулятора |

Всё из первой таблицы — артефакты сборки: менять нельзя. Пересборка из `src/` возможна (`make build`, см. `build/README.md`), но эталонный `Dreamscape.exe` в репо не перезаписывается.

## Файлы данных (основная рабочая область)

### `dreamscape-learned.json`
```json
{ "version": 1, "maps": { "<mapId>": { "<сырой OCR-текст>": [xPct, yPct] } } }
```
- Ключи предметов — **сырые OCR-строки**: микс ru/en, опечатки распознавания («btbtes», «ba3a», «luна» с кирилл. «а», «hacoc»). Один предмет может встречаться в двух языковых формах («first aid kit» / «аптечка»).
- `xPct`, `yPct` — проценты экрана 540×960 (не пиксели).
- Файл пишется ботом (заучивание) и копируется между машинами — ручные правки согласовать с этим.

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

### `dreamscape_custom_maps.json`
```json
[ { "id": "custom-1", "name": "Новая карта 1" } ]
```
Кастомные карты, созданные пользователем; id совпадает с именем сцены и ключом в learned.json.

### `dreamscape_ru_names.txt`
- UTF-8, ~630 строк. Формат строк: `english name = русское название; синоним 2; ...` (разделитель синонимов — `;`).
- Строки с `#` — комментарии; первые 5 строк — заголовок с описанием формата.
- Словарь англ.→рус. названий предметов, по которому сопоставляется OCR-текст.

### `dreamscape_scenes/*.png`
- Имя файла = id карты (`market.png`); варианты одного скрина — `__2`, `__3` (`market__2.png`).
- Используется для распознавания «на какой карте мы» по сходству.

### `logs/<дата>_<время>_<эмулятор>_app.log`
- UTF-8; формат строк — см. `docs/agents/testing.md`.

## База карт (52 карты, проверено по байт-коду)

В эталонном `Dreamscape.exe` база вшита в код (`MAP_DATA_B85`); в `src/` и
новых сборках — во внешних файлах `dreamscape_maps/` в корне репо
(в onedir-сборке попадает в `_internal/dreamscape_maps/`, поиск через
`sys._MEIPASS`). 40 solo + 12 co-op, сезоны 2–5 (в каждом сезоне 10 solo +
3 co-op). Идентификаторы:

| Сезон | Solo | Co-op |
|---|---|---|
| 5 | `garden-season-5`, `windmill-season-5`, `hangar-season-5`, `farmhouse-season-5`, `kitchen-season-5`, `city-hall-season-5`, `hospital-season-5`, `bedroom-season-5`, `court-season-5`, `mine-season-5` | `dock`, `inn-season-5`, `cafes` |
| 4 | `winter-garden`, `lighthouse`, `reading-room`, `docks`, `dining-car`, `chinese-temple`, `snow-lodge`, `amusement-park`, `repair-shop`, `ferris-wheel` | `ocean-paradise`, `luminari-citadel-day-2`, `conquering-sword-day-1` |
| 3 | `bandstand`, `aquarium`, `museum`, `terminal`, `courtyard`, `garage`, `classroom`, `ship-deck`, `attic`, `mansion` | `fishing-hut`, `tree-of-life`, `greenhouse` |
| 2 | `barracks`, `workshop`, `arena`, `ballroom`, `square`, `forge`, `stable`, `market`, `outpost`, `office` | `monument`, `enlistment-office`, `command-center` |

- Запись карты: `id`, `name`, `season`, `coop`, предметы с координатами (проценты), группы предметов по стадиям (`stages` есть у 51 из 52 карт).
- Файловая раскладка `dreamscape_maps/`:
  - `index.json` — список `scene_id` **в порядке карт** (номера `--map N`, нумерация `--list-maps`);
  - `<scene_id>/scene.json` — `{"id", "name", "season", "coop", "items": [...], "coords": {item: [x, y]}}`; `items` хранится явно (не как объединение стадий — у `greenhouse` 0 стадий, но 33 предмета);
  - `<scene_id>/stage-NN.json` — `{"items": [...]}` на стадию.
- `COORD_OVERRIDES` — константа в `dreamscape_bot/maps.py` (из оригинала): точечные правки координат `{map_id: {item: (x%, y%)}}`, 22 карты / 42 координаты; при загрузке сливается поверх файлов и добавляет предметы в `items`.
- В эталонном exe данные вшиты как `MAP_DATA_B85` (base85 поверх zlib-JSON) — формула декодирования и полный состав — в `docs/agents/architecture.md`.

## Конвенции текста

- Все текстовые файлы — UTF-8 (`.editorconfig`: `charset = utf-8`, `end_of_line = lf`). Консоль Windows может показывать кириллицу криво — это кодпейдж консоли, не битые файлы.
- `.gitattributes` содержит чужие правила для `*.svelte` (скопированы из другого проекта) — не нести их в новые файлы.
