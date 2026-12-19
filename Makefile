# Билдер бота Dreamscape из src/ (PyInstaller onedir + архив-установочник).
# PyInstaller не кросс-компилирует: каждая платформа — на своей ОС.
# Результат лежит в build/installers/ (архив) и build/dist/ (onedir).

PYTHON   ?= python3
VERSION  ?= 1.0.0
BUILD    := $(PYTHON) build/build.py
EVENT    ?= build/.venv/Scripts/python
MAP      ?= market
PORT     ?= 5553

.PHONY: all build build-windows build-macos build-linux venv event event-smoke clean help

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

event: ## стенд-эмулятор события (make event MAP=market PORT=5553)
	$(EVENT) event/event_emulator.py --map $(MAP) --port $(PORT)

event-smoke: ## смоук стенда: 7 ADB-проверок без бота (make event-smoke PORT=5554)
	$(EVENT) event/event_smoke.py --port $(PORT)

clean: ## убрать артефакты (work/, dist/, installers/)
	$(PYTHON) -c "import shutil, pathlib; [shutil.rmtree(pathlib.Path('build') / p, ignore_errors=True) for p in ('work', 'dist', 'installers')]"

help:
	@echo "  build          - собрать для текущей платформы"
	@echo "  build-windows  - Windows (только на Windows)"
	@echo "  build-macos    - macOS (только на macOS)"
	@echo "  build-linux    - Linux (только на Linux)"
	@echo "  venv           - только создать/обновить build/.venv"
	@echo "  event          - стенд-эмулятор события (MAP=market, PORT=5553)"
	@echo "  event-smoke    - смоук стенда: 7 ADB-проверок без бота (PORT=5553)"
	@echo "  clean          - удалить build/work, build/dist, build/installers"
	@echo "варианты: make build VERSION=1.2.0, make build PYTHON=python"
