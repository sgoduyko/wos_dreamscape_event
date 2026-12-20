# Восстановленный исходник бота Dreamscape

Исходников бота в репозитории не было: `Dreamscape.exe` — сборка PyInstaller
(Python 3.14, onedir). Код извлечён из PyZ-архива exe (`dreamscape_bot.pyc`,
`dreamscape_app.pyc` — marshaled code, CPython 3.14) и декомпилирован
**pycdc-rs v0.8.4**, затем **проверен и поправлен** по ground truth
(исходный байт-код, константы, встроенная БД карт). Это не «сырой» вывод
декомпилятора — см. раздел «Верификация».

| Файл | Назначение |
|---|---|
| `dreamscape_bot/` | ядро, пакет: `maps.py` (карты из `dreamscape_maps/`), `ocr.py` (RapidOCR), `targets.py` (цели), `learn.py` (координаты), `adb.py`, `auto.py` (`--auto`), `scenes.py`, `cli.py` (`--image`/`--list-maps`), `__init__.py` (публичный интерфейс — то, что видит `dreamscape_app.py`), `__main__.py` (CLI-вход) |
| `dreamscape_app.py` | tkinter-GUI: эмуляторы, потоки, лог, настройки; `import dreamscape_bot as bot` + monkey-patch — без изменений |

Запуск исходника: `python src/dreamscape_bot/__main__.py --image dreamscape_scenes/market.png`
(CWD = корень репо; данные — рядом: `dreamscape_maps/`, `dreamscape_scenes/`, `dreamscape-learned.json`).

**Карты вынесены из кода**: встроенного `MAP_DATA_B85` в исходнике больше нет.
База (52 карты, 40 solo + 12 co-op) лежит в `dreamscape_maps/` в корне репо:
`index.json` (порядок = номера карт), на сцену папка `<scene_id>/` с
`scene.json` (`id`, `name`, `season`, `coop`, `coords`, `items` — явное,
не объединение стадий) и `stage-NN.json` (`{"items": [...]}` по стадиям).
Загружается в `maps.py` при старте; `COORD_OVERRIDES` (из оригинала)
сливается поверх файлов так же, как раньше. Порядок в `index.json` не менять
(от него зависят номера `--map N` и нумерация `--list-maps`).

Эталонная сборка exe из репо **не перезаписывается**: артефакты
(`Dreamscape.exe`, `_internal/`, `adb.exe`) не трогаются. Но исходник
**пересобирается**: `make build` (PyInstaller onedir + архив в
`build-result/installers/`, см. `build/README.md`) — для каждой платформы на её
собственной ОС. Для прямого запуска исходника нужен Python 3.12–3.14
(используются PEP 701 f-strings) и зависимости из `_internal/`
(cv2, numpy, rapidocr, onnxruntime, shapely, pyclipper, PIL, yaml).

## Методы верификации

Все проверки выполнялись на CPython 3.14.9 (исходный exe собран на 3.14.0/1 —
см. «Ожидаемые отличия»).

1. **Структурная.** Каждый code object оригинального `.pyc` сравнивается с
   code object, скомпилированным из восстановленного исходника: `co_names`,
   `co_varnames`, `co_cellvars`, `co_consts` и последовательность инструкций
   (нормализованная: кодовым объектам — имена, прыжкам — дельты, фьюз-операциям
   — аргумент `16·a + b`). Скрипт: `align2.py` (рабочая директория, вне репо).
   Итог: **85 code objects (bot) + 60 (app)**; все оставшиеся различия —
   только перечисленные ниже артефакты компилятора.
2. **Данные.** Оба модуля исполнены, все 124 (bot) и 41 (app) имена верхнего
   уровня сравнены: `MAPS` — **52 карты (40 solo + 12 co-op) в точности**,
   `MAP_DATA_B85` (46245 символов) — в точности, `SOLO_MAP_COUNT` = 40,
   остальные константы — без различий.

   После разбивки на пакет: `dreamscape_maps/` сгенерирована из того же
   декодированного `MAP_DATA_B85`; round-trip сверен по всем 52 записям
   (порядок, coords + `COORD_OVERRIDES`, stages, items), `--list-maps` и
   `--image`-прогон дают тот же результат, что оригинальный файл.
3. **Поведенческая.** Оригинальный байт-код и восстановленный исходник
   запущены с одним `--image <сцена>`: stdout побайтово одинаков,
   `dreamscape-preview.png` одинаков по SHA-256, код выхода одинаков (2 —
   штатный «TEST NOT PASSED» для тестовой сцены).

## Уровень совпадения по функциям

- **Полный побайтовый эквивалент** (после нормализации): `wait_for_touch`
  (365/365 инструкций, 0 различий), `match_targets` (441/441), `App._pump`
  (208/208), `tcp_open`, `read_image_targets`, genexpr'ы списков целей и др.
- **Только артефакты компилятора** (см. ниже), семантика доказана
  сопоставлением с кандидатов: `pixel_to_scene_percent`, `run_auto_mode`
  (28 блоков — только дистанции прыжков), `main`, `choose_device`,
  `load_learned_coordinates`, `load_ru_names`, `load_scene_refs`,
  `discover_touchscreen`, `print_map_list`, `candidate_scenes`,
  `resolve_map_hint`, `annotate`, `DreamscapeError`, `App` (тело класса),
  `App._run_worker`, `Worker`, `_StopProxy`, `ThreadRouter`, `find_instances`.

## Ожидаемые отличия (артефакты 3.14.0/1 → 3.14.9)

Фиксируются как известные, **не чинятся**:

- **Дистанции дальних прыжков**: `JUMP_BACKWARD d-1066` → `d-1062` и т.п. —
  следствия разного числа «сырых» инструкций в ранней части функции;
  порядок операций идентичен.
- **Расположение фьюз-операций** (`LOAD_FAST_LOAD_FAST`,
  `STORE_FAST_LOAD_FAST`, `LOAD_FAST_BORROW_LOAD_FAST_BORROW`): аргумент
  фьюза = `16·первый + второй` (проверено: 17=1·16+1, 594=37·16+2,
  1309=81·16+13…); 3.14.0 и 3.14.9 склеивают соседние пары в разных местах —
  операнды те же.
- `LOAD_FAST` / `LOAD_FAST_BORROW` / `LOAD_FAST_CHECK` — переименование/
  замена той же операции между 3.14.0 и 3.14.9, семантически эквивалентно.
- `JUMP_BACKWARD` vs `JUMP_BACKWARD_NO_INTERRUPT`.
- Форма `continue`/`break`: forward-jump в одну версию vs backward-jump в
  другой (тело цикла и цели прыжка совпадают).
- **`__firstlineno__`**: значение ≥ 256 кладётся в `co_consts` (сдвигает
  **все** индексы констант тела класса — причина 28 блоков в `App` и одного
  блока в `DreamscapeError`, `Worker`, `_StopProxy`, `ThreadRouter`);
  < 256 — `LOAD_SMALL_INT`. Зависит только от номера строки в исходнике.
- **`__annotate__`** (PEP 649, отложенные аннотации) исключены из сравнения;
  строки аннотаций, напечатанные pycdc в кавычках, приняты как есть.

## Ошибки пycdc-rs, найденные и исправленные

Компилятор 3.14 выкидывает мёртвый код после безусловных `return`/`continue`,
из-за чего pycdc выдаёт переставленные конструкции. Найденные дефекты:

1. `any(...)`/`all(...)` — 3 места (генераторные выражения с лишними/
   потерянными элементами).
2. `assert` — 2 места (декомпилятор напечатал `if ...: raise AssertionError`).
3. `box_centre` — дублирование try/except-веток.
4. `_run_worker`, `_update_worker`, `load_profiles` — восстановление
   структуры (переставленные операторы в конце циклов).
5. **`wait_for_touch`** — дублированный инлайновый блок `poll/terminate/wait`
   перед `return x, y`; в оригинале очистка процесса только в `finally`.
   После правки функция побайтово идентична оригиналу.
6. **`pixel_to_scene_percent`** — финальный `return` был безусловным: кортеж
   процентов возвращался и для точек **вне** прямоугольника сцены. Исправлено:
   вложенные `if left <= x <= right: if top <= y <= bottom: return …`,
   иначе `return` (None).
7. **`tcp_open`** — лишний `sock.close()` в `except`; в оригинале закрывает
   только `finally` (в моей версии close вызывался дважды).

## Рабочие артефакты верификации

Скрипты и дампы — вне репозитория, в
`C:\Users\catOwner\AppData\Local\Temp\opencode\ds_extract\`:

- `align2.py` → `out/align2.txt` — полный остаток по всем code objects;
- `focus_diff.py` → `out/focus_diff.txt` — блок-дифф мелких функций;
- `sbs2.py`/`sbs3.py` → `out/sbs2.txt`/`out/sbs3.txt` — параллельный dis
  оригинал/новый с номерами строк оригинала;
- `runam_diff.py` → `out/runam_diff.txt` — блок-дифф `run_auto_mode`;
- `verify_final.py` — структурная проверка (co_names/varnames/consts +
  посимвольный dis крупных функций);
- `data_check.py` — сравнение данных верхнего уровня (MAPS и пр.);
- `parity.py` + `runone.py` — поведенческий parity (`--image`);
- `out/embedded_maps.json`, `out/toplevel_values.txt` — data-оракулы.

Оракулы байт-кода: `out/pyz/dreamscape_bot.pyc` (marshal всего файла) и
`out/dreamscape_app_314.pyc` (marshal с 16-го байта, без 16-байтового
заголовка pyc).
