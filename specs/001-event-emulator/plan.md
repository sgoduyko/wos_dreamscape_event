# Implementation Plan: Эмулятор события Dreamscape (event-emulator)

**Branch**: `001-event-emulator` | **Date**: 2026-12-19 | **Spec**: [spec.md](./spec.md)

**Note**: This template is filled in by the `/speckit.plan` command; its definition describes the execution workflow.

## Summary

Dev-стенд, который эмулирует **само событие** этапа Dreamscape: ADB
device-side на `127.0.0.1:5553` (Python stdlib + PIL + tkinter, без новых
зависимостей), который отдаёт сцену выбранной карты как PNG-скриншот
720×1280 (reference-геометрия 930×2048 × 0.625) и убирает предмет с
картинки по тапу `input tap`; текущая сцена показывается в собственном
живом окне стенда (read-only, FR-008). Состав сцены — из данных репозитория
(`MAPS` из `src/dreamscape_bot.py`, `dreamscape_scenes/`,
`dreamscape-learned.json`, `dreamscape_ru_names.txt`), поэтому OCR бота
видит реальные названия. Переходы этапов — по правилам игры
(`TRANSITION_SCAN_DELAY_SECONDS`, completion-экран). Код бота
(`src/`) запускается **без изменений**: `python src/dreamscape_bot.py
--serial 127.0.0.1:5553 --auto`. Верификация (Constitution IV):
`make event-smoke` (7 пунктов ADB-поверхности) + полный прогон бота с
сверкой сигналов логов по `docs/agents/testing.md` (SC-005).

## Technical Context

**Language/Version**: Python 3.10+ (stdlib: `socket`, `threading`,
`struct`, `argparse`, `json`, `logging`, `tkinter`); рендер сцены —
Pillow; окно стенда — tkinter (read-only, FR-008).
Фактический запуск через `build/.venv` (Python 3.12+, там уже есть
PIL) — как у существующих Makefile-целей.

**Primary Dependencies**: только stdlib + Pillow (`build/.venv`);
`adb.exe` 37.0.1 из корня репо — как ADB-клиент для верификации.
Новых pip-зависимостей нет (research R1).

**Storage**: данные репо — **read-only** (`dreamscape-learned.json`,
`dreamscape_scenes/*.png`, `dreamscape_ru_names.txt`, `MAPS` из
`src/` — чтение только). Пишет эмулятор только журнал
`logs/event-<YYYYmmdd-HHMMSS>.log` (UTF-8, русский). Всё состояние
сессии — в памяти процесса; новый запуск = чистое состояние (R11).

**Testing**: тест-сьютов нет (Constitution IV, как во всём репо).
Верификация ручная: `make event-smoke` (connect, devices -l, screencap
PNG 720×1280, тап убрал предмет, 10 пустых тапов — без изменений,
rc=0) + полный прогон кода определения/обучения бота против стенда и
сверка сигналов по `docs/agents/testing.md` (quickstart.md, контракты).

**Target Platform**: Windows (PowerShell, `adb.exe`), loopback
`127.0.0.1:<port>`; код stdlib-портируем, но стенд для Windows-dev.

**Project Type**: dev-инструмент / CLI + окно сцены (tkinter, read-only;
внешний стенд, **не часть** пакированного бота и не попадает в
PyInstaller-сборку).

**Performance Goals**: ответ на `exec-out screencap -p` — перерисовка
PNG 720×1280 заметно быстрее таймаута бота 30 c (цель < 1 с); тап
обрабатывается синхронно при получении `input tap`; WRTE без ACK —
15 c, idle-соединение — 900 c (аварийный; R4/R5, adb-device.md §5).

**Constraints**: FR-005 — никаких правок `src/`, форматов данных
(Constitution II) и эталонной сборки; консоль CP866-безопасная
(алфавит, `« »`, `—`; без `…`, `'`, `'` — R12); пиксельный контракт —
720×1280 скриншот, reference 930×2048, масштаб 0.625, сдвиг x≈69.4
(R7); координаты предметов — проценты 0–100 относительно сцены;
порт 5553 не должен конфликтовать с реальными BlueStacks-портами.

**Scale/Scope**: 4 Python-файла в `event/` (3 модуля + smoke-скрипт) +
2 Makefile-цели + 1 документ; 52 карты (40 solo + 12 co-op) из `MAPS` —
все рендерятся (FR-004, решение 2026-12-19: фон = захваченная сцена
либо нейтральный фон + подписанная сетка); ровно 3 вида ADB-сервисов
(`exec:` screencap, `shell,v2` input tap, прочий shell → exit 0);
13 файлов сцен в `dreamscape_scenes/` (10 уникальных карт + варианты
`__2` + `custom-1.png`).

## Constitution Check

Конституция v1.0.0 (2026-12-19). Gate 1 — до Phase 0 (пройден;
research.md построен на проверенных фактах). Gate 2 — после Phase 1
(дизайн: data-model.md, contracts/, quickstart.md).

| Принцип | Статус | Комментарий |
|---|---|---|
| I. Data-Only Scope (NON-NEGOTIABLE) | ⚠️ **отклонение** | Добавление исполняемого каталога `event/` — за рамками перечня (данные, сцены, логи, доки, спеки). Обоснование и отложенная поправка — ниже, Complexity Tracking. |
| II. Runtime Compatibility (NON-NEGOTIABLE) | ✅ | Форматы `dreamscape-learned.json`, `dreamscape_ru_names.txt`, сцен не меняются; эмулятор читает их read-only и никогда не пишет (R11). |
| III. Data Fidelity | ✅ | Сырые OCR-ключи и имена из `MAPS`/`dreamscape-learned.json` используются как есть; никакой нормализации/дедупликации. |
| IV. Verify Before Commit | ✅ (процедурно) | Смоук `make event-smoke` + полный прогон бота + сверка сигналов логов (`docs/agents/testing.md`); коммит без верификации не выполняется (R13). |
| V. Documentation Discipline | ✅ | Доки стенда — отдельный файл `docs/agents/event-emulator.md`, хаб `AGENTS.md` дополняется строкой; русский язык, идентификаторы/команды — в исходном виде. |

## Project Structure

### Documentation (this feature)

```text
specs/001-event-emulator/
├── plan.md              # This file (/speckit.plan command output)
├── research.md          # Phase 0 output (/speckit.plan command)
├── data-model.md        # Phase 1 output (/speckit.plan command)
├── quickstart.md        # Phase 1 output (/speckit.plan command)
├── contracts/           # Phase 1 output (/speckit.plan command)
│   ├── cli.md
│   └── adb-device.md
└── tasks.md             # Phase 2 output (/speckit.tasks command - NOT created by /speckit.plan)
```

### Source Code (repository root)

```text
event/
├── event_emulator.py   # ADB device-side (aprotocol: CNXN/OPEN/OKAY/WRTE/CLSE),
│                       #   цикл сессии (LISTENING->ARMED->RUNNING->COMPLETED),
│                       #   hit-test тапов (R9), переходы этапов (R10), журнал
├── scene_render.py     # рендер PNG 720x1280 (PIL): рамка SCENE_RECT, фон
│                       #   dreamscape_scenes/<map>.png, layout-полоса, stage-text,
│                       #   предметы+подписи, target-bar 1x3/2x3, completion-оверлей
├── event_window.py     # окно сцены стенда (tkinter, read-only, FR-008):
│                       #   текущая сцена, авто-обновление при удалении предмета
│                       #   / переходе этапа; клики по окну игнорируются
└── event_smoke.py      # make event-smoke: 7-пунктная проверка ADB-поверхности
                        #   без бота (contracts/cli.md), отчёт PASS/FAIL

Makefile                # поправки: цели event (MAP=, PORT=) и event-smoke (PORT=)
docs/agents/event-emulator.md   # документация стенда (Constitution V)
```

**Structure Decision**: каталог `event/` в корне репо (R13) — отдельный
от `src/` (исходники бота, read-only для этой фичи) и `_internal/`
(артефакт сборки, не трогать). Это не web/mobile-приложение — вариант
«single project» из шаблона в минимальной форме: 3 модуля
CLI-инструмента (ADB-сторона, рендер, окно) + smoke-скрипт
(верификация, Constitution IV) + Makefile-цели + один документ. Никаких новых пакетов/дистрибутивов;
стенд не входит в PyInstaller-сборку бота.

## Complexity Tracking

> **Fill ONLY if Constitution Check has violations that must be justified**

| Violation | Why Needed | Simpler Alternative Rejected Because |
|-----------|------------|-------------------------------------|
| Конституция I (data-only scope): добавление исполняемого каталога `event/` в репозиторий | Заявленная цель фичи — прогнать восстановленный код бота (`src/`) без изменений по определениям и обучению; для этого нужен живой ADB-транспорт (screencap/tap) с устройством-подставкой. Принцип I сформулирован до восстановления `src/` (предполагал «исходников нет»). Рамка подтверждена пользователем на этапе specify (Q1: A, Q2: A — ADB-порт, клик = касание) | Только-данные (правки JSON/сцен) не дают live-ADB-поверхности — это ядро фичи (FR-002). Реальный эмулятор (AVD/BlueStacks) — тяжелее, требует Android SDK и реальной игры, а поведение бота всё равно проверялось бы на той же сцене; отклонено в R1 как избыточное |

Поправка Конституции (Principle I → v1.1.0: допустить исполняемые
dev-инструменты в отдельном каталоге, не входящие в сборку) — **отложена
пользователем на отдельный шаг Governance** (обсуждение и явное
подтверждение). До поправки фича опирается на подтверждённую рамку
specify; план фиксирует отклонение и не распространяет его на `src/`,
данные и эталонную сборку.
