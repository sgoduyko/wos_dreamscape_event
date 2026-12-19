# AGENTS.md

**wos_dreamscape_event** — пакированный Windows-бот «Dreamscape» для игрового этапа «Воспоминания о грезах» (wos). Бот управляет несколькими BlueStacks-эмуляторами через ADB: распознаёт карту этапа, читает цели по OCR и кликает по предметам.

## Что здесь есть (и чего НЕТ)

- **Исходников бота в репозитории нет.** `Dreamscape.exe` — сборка PyInstaller (Python 3.14, onedir); код приложения встроен в exe. Местоположение исходников неизвестно — запросы на изменение логики бота передавать пользователю, самостоятельно «чинить код» невозможно.
- **Рабочая область — данные:** JSON-файлы в корне, `dreamscape-learned.json`, `dreamscape_ru_names.txt`, сцены `dreamscape_scenes/*.png`, логи в `logs/`.
- `_internal/` — бандлы сторонних библиотек (cv2, numpy, onnxruntime, rapidocr, shapely, pyclipper, PIL, yaml). Это артефакт сборки: не редактировать, не «рефакторить», .py внутри — не наш код.
- `adb.exe` + `AdbWin*.dll` — бандл ADB, артефакт сборки.
- Пользовательская документация бота (рус.): `README Dreamscape.txt`. `README.md` — заглушка.

## Запуск

```
Dreamscape.exe    # GUI на tkinter, запускать из этой папки
```

В каждом BlueStacks: Настройки → Дополнительно → ADB → включить. Язык бота ru/en — в `dreamscape_settings.json`.

## Ключевые грабли

- Ключи предметов в `dreamscape-learned.json` — **сырые OCR-строки** со скрина: микс ru/en с ошибками («btbtes», «ba3a», «luна» с кириллической «а»). Один предмет может быть записан на двух языках («first aid kit» / «аптечка») — перед чисткой/дедупликацией сверять по смыслу.
- Координаты в `dreamscape-learned.json` — **проценты экрана** (0–100), не пиксели. Разрешение игры 540×960.
- Имя файла сцены = id карты; суффикс `__2`/`__3` — вариант того же скрина (map `market` → `market.png`, `market__2.png`).
- Все текстовые файлы — UTF-8, но консоль Windows (CP866) показывает логи криво — читать в UTF-8.
- Тестов, CI, линтеров нет. Верификация = запуск exe + чтение логов (см. `docs/agents/testing.md`).
- `dreamscape_scenes/` содержит только захваченные сцены (15 шт.); 52 карты (40 solo + 12 co-op) вшиты в exe и в репо не видны.

## Тематические документы

| Тема | Файл |
|---|---|
| Архитектура: пайплайн и поток данных | `docs/agents/architecture.md` |
| Возможности бота | `docs/agents/features.md` |
| Модули и форматы файлов | `docs/agents/modules.md` |
| Тестирование и верификация | `docs/agents/testing.md` |

## Spec-Kit

Установлен SDD-воркфлоу: команды `/speckit.constitution` → `/speckit.specify` → `/speckit.plan` → `/speckit.tasks` → `/speckit.implement` → `/speckit.converge` (`.opencode/commands/`), инфраструктура в `.specify/`. Конституция ещё не написана (шаблон-заглушка в `.specify/memory/constitution.md`) — начать с `/speckit.constitution`.
