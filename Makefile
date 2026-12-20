# Билдер бота Dreamscape из src/ (PyInstaller onedir + архив-установочник).
# PyInstaller не кросс-компилирует: каждая платформа — на своей ОС.
# Результат — в build-result/ (onedir + архив), промежуточные — build-temp/
# (обе папки в корне репозитория, в .gitignore).

PYTHON   ?= python3
VERSION  ?= 1.0.0
BUILD    := $(PYTHON) build/build.py
EVENT    ?= build/.venv/Scripts/python
MAP      ?= market
PORT     ?= 5553
EVENT_LANG ?= ru
ADB      ?= adb.exe

.PHONY: all build build-windows build-macos build-linux venv event event-smoke adb-connect admin clean help

all: build

build: ## собрать для текущей платформы
	$(BUILD) --version $(VERSION)

build-windows: ## Windows (только на Windows)
	$(BUILD) --target windows --version $(VERSION)

build-macos: ## macOS (только на macOS)
	$(BUILD) --target macos --version $(VERSION)

build-linux: ## Linux (только на Linux)
	$(BUILD) --target linux --version $(VERSION)

venv: ## только создать/обновить build/.venv
	$(BUILD) --ensure-venv

event: ## стенд-эмулятор события (make event MAP=market PORT=5553 EVENT_LANG=ru)
	$(EVENT) event/event_emulator.py --map $(MAP) --port $(PORT) --lang $(EVENT_LANG)

event-smoke: ## смоук стенда: 7 ADB-проверок без бота (make event-smoke PORT=5554)
	$(EVENT) event/event_smoke.py --port $(PORT) --lang $(EVENT_LANG)

admin: ## админ-панель всех карт (read-only, make admin)
	$(EVENT) admin/admin.py

adb-connect: ## ADB-подключение к стенду (make adb-connect PORT=5553)
	$(ADB) connect 127.0.0.1:$(PORT)

clean: ## убрать артефакты сборки (build-result/, build-temp/)
	$(PYTHON) -c "import shutil, pathlib; [shutil.rmtree(pathlib.Path(p), ignore_errors=True) for p in ('build-result', 'build-temp')]"

help:
	@echo "  build          - собрать для текущей платформы"
	@echo "  build-windows  - Windows (только на Windows)"
	@echo "  build-macos    - macOS (только на macOS)"
	@echo "  build-linux    - Linux (только на Linux)"
	@echo "  venv           - только создать/обновить build/.venv"
	@echo "  event          - стенд-эмулятор события (MAP=market, PORT=5553, EVENT_LANG=ru|en)"
	@echo "  event-smoke    - смоук стенда: 7 ADB-проверок без бота (PORT=5553)"
	@echo "  admin          - админ-панель всех карт (read-only)"
	@echo "  adb-connect    - ADB-подключение к стенду (PORT=5553)"
	@echo "  clean          - удалить build-result/, build-temp/ (артефакты сборки)"
	@echo "варианты: make build VERSION=1.2.0, make build PYTHON=python"
