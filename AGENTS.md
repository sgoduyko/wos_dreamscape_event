# AGENTS.md

**wos_dreamscape_event** — пакированный Windows-бот «Dreamscape» для игрового этапа «Воспоминания о грезах» (wos). Бот управляет несколькими BlueStacks-эмуляторами через ADB: распознаёт карту этапа, читает цели по OCR и кликает по предметам.

## Что здесь есть (и чего НЕТ)

- **Исходники бота есть: `src/`** (пакет `dreamscape_bot/` — ядро, разбито на модули; `dreamscape_app.py` — GUI), восстановлены из `Dreamscape.exe` (PyInstaller, Python 3.14, onedir) и верифицированы по байт-коду, данным и поведению — см. `src/README.md`. Изменение логики бота — править `src/`. `Dreamscape.exe` + `_internal/` — эталонная сборка «как было», не пересобирается в репо.
- **Сборка installers из `src/`**: билдер в `build/` (PyInstaller), результат — `build-result/` (onedir + архив), промежуточные файлы — `build-temp/` (обе папки в корне репо, в .gitignore); команды — `Makefile` (`make build`, `make clean`), документация — `build/README.md`.
- **Стенд-эмулятор события: `event/`** — фейковое ADB-устройство `127.0.0.1:<port>`, рендерит сцену события и детерминированный hit-test; позволяет гонять неизменённый бот (`--serial 127.0.0.1:<port> --auto`) без BlueStacks (спецка `specs/001-event-emulator/`). Запуск: `make event MAP=market` (+ `make event-smoke`). Документация: `docs/agents/event-emulator.md`.
- **Рабочая область — данные:** `cards/` — **единый источник данных карт** (feature 003, конституция v2.0.0): папка на карту `cards/<id>/` = `metadata.json` + `cords/coords.json` (единый набор координат) + `*.png` (сцены, до 3). Его читают/пишут бот `src/`, GUI, админка `admin/` и стенд `event/`. Плюс `dreamscape_ru_names.txt` (словарь имён), JSON в корне (`dreamscape_settings.json` и др.), логи в `logs/`. **Легаси:** `dreamscape-learned.json`, `dreamscape_custom_maps.json`, `dreamscape_scenes/` (читает/пишет эталонный exe), `dreamscape_maps/` (декодированный экспорт вшитой БД) — остаются до верификации как откат; удаление — отдельный шаг (конституция I). Инструмент миграции `admin/build_cards.py` — одноразовый (выполнен 2026-12-20), сейчас не запускается; хранится для аудита.
- `_internal/` — бандлы сторонних библиотек (cv2, numpy, onnxruntime, rapidocr, shapely, pyclipper, PIL, yaml). Это артефакт сборки: не редактировать, не «рефакторить», .py внутри — не наш код.
- `adb.exe` + `AdbWin*.dll` — бандл ADB, артефакт сборки.
- Пользовательская документация бота (рус.): `README Dreamscape.txt`. `README.md` — заглушка.

## Запуск

```
Dreamscape.exe    # эталон: GUI на tkinter, запускать из этой папки
python src/dreamscape_app.py    # исходник: GUI (Python 3.12+; зависимости из _internal/ или build/.venv)
python src/dreamscape_bot/__main__.py --image cards/market/market.png   # тестовый прогон OCR
make build        # собрать installers из src/ (см. build/README.md)
```

В каждом BlueStacks: Настройки → Дополнительно → ADB → включить. Язык бота ru/en — в `dreamscape_settings.json`.

## Ключевые грабли

- Ключи предметов в `cards/<id>/cords/coords.json` — **сырые OCR-строки** со скрина: микс ru/en с ошибками («btbtes», «ba3a», «luна» с кириллической «а»). Один предмет может быть записан на двух языках («first aid kit» / «аптечка», «beehive» / «улей») — перед чисткой/дедупликацией сверять по смыслу.
- Координаты — **проценты области сцены** (0–100), не пиксели: `item_pixel` применяет их к `SCENE_RECT` (21,224,909,1676) на эталоне 930×2048, а не ко всему экрану.
- Картинки сцен — в папке карты: `cards/market/market.png`, варианты `market__2.png` (до 3 на карту).
- Все текстовые файлы — UTF-8 (файлы `cards/` — CRLF без BOM; бот читает `utf-8-sig`), но консоль Windows (CP866) показывает логи криво — читать в UTF-8.
- Тестов, CI, линтеров нет. Верификация = запуск exe + чтение логов (см. `docs/agents/testing.md`).
- `cards/` содержит 53 карты (52 базовые: 40 solo + 12 co-op; + 1 кастомная `custom-1`) и 14 сценных PNG (11 карт со скриншотами). В эталонном exe база вшита как `MAP_DATA_B85`.
- `metadata.order` в `cards/<id>/metadata.json` (0–52) задаёт **порядок карт** — номера `--map 23` и нумерация в `--list-maps` зависят от него; при правках карт порядок не менять. `metadata.items` хранит предметы явно (не как объединение стадий) — у `greenhouse` 0 стадий, но есть предметы.

## Тематические документы

| Тема | Файл |
|---|---|
| Архитектура: пайплайн и поток данных | `docs/agents/architecture.md` |
| Возможности бота | `docs/agents/features.md` |
| Модули и форматы файлов | `docs/agents/modules.md` |
| Тестирование и верификация | `docs/agents/testing.md` |
| Стенд-эмулятор события (гонять бота без эмулятора) | `docs/agents/event-emulator.md` |
| Админ-панель карт (read-only, `make admin`) | `docs/agents/map-admin.md` |
| Исходники: происхождение и верификация | `src/README.md` |
| Сборка installers | `build/README.md`, `Makefile` |

## Spec-Kit

Установлен SDD-воркфлоу: команды `/speckit.constitution` → `/speckit.specify` → `/speckit.plan` → `/speckit.tasks` → `/speckit.implement` → `/speckit.converge` (`.opencode/commands/`), инфраструктура в `.specify/`. Конституция **v2.0.0 ратифицирована** (2026-12-20, поправки к v1.0.0 от 2026-12-19): принципы I–V — data-only scope, runtime-совместимость (данные карт — `cards/`, единый источник), data fidelity, верификация до коммита, дисциплина документации — `.specify/memory/constitution.md`.
