# Сборка бота Dreamscape из исходников

Собирает onedir-приложение из `src/` (PyInstaller) и упаковывает его в
архив-«установочник». Исходники в `src/` — восстановленные из
`Dreamscape.exe`, верификация описана в `src/README.md`.

## Команды (из корня репозитория)

```
make build          # собрать для ТЕКУЩЕЙ платформы
make build-windows  # только на Windows  -> build-result/installers/Dreamscape-<версия>-windows-<арх>.zip
make build-macos    # только на macOS    -> build-result/installers/...tar.gz (+ .dmg, если есть hdiutil)
make build-linux    # только на Linux    -> build-result/installers/...tar.gz
make venv           # только создать/обновить build/.venv
make clean          # удалить build-result/, build-temp/ (артефакты сборки)
make help           # список целей
```

`make` не обязателен: `python build/build.py --help` — тот же сетап вручную
(`--target`, `--version`, `--python`, `--ensure-venv`).

Варианты в Makefile: `make build VERSION=1.2.0`, `make build PYTHON=python`.

## Как это работает

1. **Интерпретатор**: скрипт выбирает Python ≥ 3.12 **с tkinter**
   (GUI-модуль импортируется на этапе анализа; исходник использует
   PEP 701 f-strings, недоступные в 3.10/3.11). По умолчанию —
   `sys.executable` и кандидаты из PATH/`py`; принудительно: `--python /путь`
   или `DREAMSCAPE_BUILD_PYTHON`. Оригинальный exe собран на 3.14 — для
   максимальной близости используйте 3.14, но подойдут и 3.12–3.13.
2. **build-venv** (`build/.venv`) — создаётся один раз, зависимости из
   `requirements-build.txt` (cv2-headless, numpy, rapidocr, onnxruntime,
   shapely, pyclipper, pillow, pyyaml, pyinstaller≥6.15 — 3.14 появился в
   PyInstaller 6.15.0).
3. **OCR-модели** (`fetch_models.py`): rapidocr качает `.onnx` лениво, при
   первом использовании движка, — билдер повторяет вызовы
   `create_ocr_engine()` из бота (дефолтный движок + ESLAV/PP-OCRv5 mobile
   для ru-режима) и скачивает в пакет. Итог — 4 модели, те же, что в
   `_internal/rapidocr/models` оригинального exe; `collect_data_files`
   берёт их в сборку, и на машине без интернета ru-режим работает.
4. **PyInstaller** (`dreamscape.spec`): onedir, GUI-режим (`console=False`),
   `collect_data_files('rapidocr')` (модели .onnx, конфиги) и
   `collect_submodules('rapidocr')` (движок подгружается через
   `importlib.import_module`), явно `shapely`/`pyclipper`. Плюс
   `cards/` (единый источник данных карт) из корня репо в
   `_internal/cards/` (PyInstaller 6 кладёт datas в `_internal/`;
   замороженный бот находит её через `sys._MEIPASS`; порядок поиска
   бота: CWD → `_internal/` → папка exe).
5. **adb**: Windows — копируются `adb.exe` + `AdbWin*.dll` из корня репо;
   macOS/Linux — бинарник `adb` из `vendor/adb/<platform>` или из PATH,
   кладётся как `adb.exe` (имя файла — то, что ищет `find_adb()`).
6. **Архив** в `build-result/installers/`: содержимое onedir лежит в корне
   архива. `cards/` уже внутри архива (`_internal/cards/`); свеже скопированная
   `cards/` рядом с `Dreamscape.exe` читается приоритетно (поиск CWD →
   `_internal/` → папка exe) — обновления данных делайте там, как у
   оригинала. `dreamscape_ru_names.txt` (словарь имён) в архив **не**
   входит — скопируйте рядом с exe, как для оригинального `Dreamscape.exe`.

## Кросс-компиляции нет

PyInstaller собирает только под свою ОС: `build-macos` на Windows упадёт с
пояснением. Для трёх платформ нужны три машины (или CI с тремя раннерами).

## Иконка

В репозитории нет `.ico`/`.icns` — сборка идёт без иконки. Если появятся:
Windows — `--icon build/icon.ico` в EXE-секции спека, macOS — `iconfile=`.

## Примечания

- `dreamscape_app.py` при старте делает `chdir` в папку с исполняемым файлом:
  настройки, `logs/`, превью и игровые данные читаются/пишутся рядом с
  приложением; `cards/` — рядом с exe (приоритет) либо в `_internal/cards/`.
- Установщик в классическом смысле (Inno Setup/NSIS для Windows, .pkg для
  macOS, .deb/.rpm для Linux) поверх архива собирается стандартными
  утилитами; в репо заготовка под них не ведётся.
