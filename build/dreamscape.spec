# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller spec: Dreamscape bot, GUI-вход (src/dreamscape_app.py), onedir.

Переменные окружения (ставит build/build.py):
  DREAMSCAPE_REPO     - корень репозитория (по умолчанию — родитель build/)
  DREAMSCAPE_VERSION  - версия (по умолчанию 1.0.0)
"""
import os
from pathlib import Path

from PyInstaller.utils.hooks import collect_data_files, collect_submodules

REPO = Path(os.environ.get('DREAMSCAPE_REPO') or Path(__file__).resolve().parent.parent)

# rapidocr подгружает движки и подмодули через importlib.import_module,
# модели (.onnx) и конфиги лежат в самом пакете — собираем явно.
datas = collect_data_files('rapidocr')
# Карты вынесены в отдельную папку cards/ (единый источник данных бота,
# 003-cards-single-source): cards/<id>/metadata.json + cords/coords.json +
# картинки сцен. Кладём в корень onedir-архива, рядом с exe.
datas += [(str(REPO / 'cards'), 'cards')]
hiddenimports = collect_submodules('rapidocr')
# ch_ppocr_det/utils.py тянет pyclipper и shapely, но пакет может не
# попасть в граф импортов (ленивая подгрузка) — указываем явно.
hiddenimports += ['shapely', 'pyclipper']

a = Analysis(
    [str(REPO / 'src' / 'dreamscape_app.py')],
    pathex=[str(REPO / 'src')],
    binaries=[],
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[],
    noarchive=False,
)
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name='Dreamscape',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=False,  # GUI-приложение: как в оригинальном exe (stdout/stderr -> devnull)
)
coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,
    name='Dreamscape',
)
