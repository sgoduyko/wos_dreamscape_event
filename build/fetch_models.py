# -*- coding: utf-8 -*-
"""Докачивает в пакет rapidocr модели, которые реально использует бот.

Модели rapidocr загружаются лениво: RapidOCR() только строит конфиг,
а скачивание .onnx происходит при первом создании движка (OrtInferSession).
Поэтому здесь повторяем ровно то, что делает бот в create_ocr_engine():
  - RapidOCR() + вызов на пробном изображении  -> дет/клс/рек (PP-OCRv6 small);
  - RapidOCR(params={Rec: ESLAV, MOBILE, PPOCRV5}) + recognize_txt([пробник])
                                                -> eslav_PP-OCRv5_rec_mobile.onnx.
Результат лежит в site-packages/rapidocr/models/ — от туда
collect_data_files('rapidocr') забирает их в сборку. Состав совпадает с
_internal/rapidocr/models оригинального exe (4 .onnx). Повторный запуск
без сети: ничего не качает (файлы уже на месте, проверка по sha256).
"""
import sys

sys.stdout.reconfigure(encoding='utf-8', errors='replace')

import cv2  # noqa: E402
import numpy as np  # noqa: E402

from rapidocr import RapidOCR  # noqa: E402

# Тот же пробник, что и в dreamscape_bot.create_ocr_engine()
probe = np.full((48, 160, 3), 255, dtype=np.uint8)
cv2.putText(probe, 'OK', (40, 34), cv2.FONT_HERSHEY_SIMPLEX, 1.0, (0, 0, 0), 2)

default = RapidOCR()
default(probe)

from rapidocr.utils.typings import LangRec, ModelType, OCRVersion  # noqa: E402

lang_type = getattr(LangRec, 'ESLAV', None)
ocr_version = getattr(OCRVersion, 'PPOCRV5', None)
if lang_type is None or ocr_version is None:
    print('в rapidocr нет LangRec.ESLAV/OCRVersion.PPOCRV5', file=sys.stderr)
    sys.exit(1)

eslav = RapidOCR(params={
    'Rec.lang_type': lang_type,
    'Rec.model_type': ModelType.MOBILE,
    'Rec.ocr_version': ocr_version,
})
eslav.recognize_txt([probe])

print('models ok')
