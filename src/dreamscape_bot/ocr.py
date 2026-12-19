'''OCR engine creation, target text extraction and matching.'''

from __future__ import annotations
import difflib
import re
import cv2
import numpy as np
from rapidocr import RapidOCR
try:
    from rapidocr.utils.typings import LangRec, OCRVersion
except Exception:
    LangRec = OCRVersion = None
from .errors import DreamscapeError
from .maps import ALL_ITEMS
from .names import build_name_index, cyrillize, normalise, ru_stem

def create_ocr_engine(lang: 'str') -> 'RapidOCR':
    if lang != 'ru':
        return RapidOCR()
    if LangRec is None:
        raise DreamscapeError('Установленный RapidOCR слишком старый для русского текста. Выполните: python -m pip install -U rapidocr')
    try:
        from rapidocr.utils.typings import ModelType
        mobile = ModelType.MOBILE
    except Exception:
        mobile = 'mobile'
    attempts = []
    for lang_name in ('ESLAV', 'CYRILLIC'):
        lang_type = getattr(LangRec, lang_name, None)
        if lang_type is not None:
            for version in ('PPOCRV5', 'PPOCRV4'):
                ocr_version = getattr(OCRVersion, version, None) if OCRVersion else None
                params = {'Rec.lang_type': lang_type, 'Rec.model_type': mobile}
                if ocr_version is not None:
                    params['Rec.ocr_version'] = ocr_version
                attempts.append((f'{lang_name}/{version}', params))
    errors = []
    probe = np.full((48, 160, 3), 255, dtype=np.uint8)
    cv2.putText(probe, 'OK', (40, 34), cv2.FONT_HERSHEY_SIMPLEX, 1.0, (0, 0, 0), 2)
    for label, params in attempts:
        try:
            engine = RapidOCR(params=params)
            engine.recognize_txt([probe])
            print(f'OCR: русская модель {label}')
        except Exception as exc:
            errors.append(f'{label}: {exc}')
            continue
        return engine
    raise DreamscapeError('Не удалось загрузить русскую модель OCR (нужен интернет при первом запуске). ' + '; '.join(errors))

def extract_ocr_texts(result) -> 'list[str]':
    '''Support current RapidOCR output and older list/tuple layouts.'''

    return [text for text, _, _ in extract_ocr_entries(result)]

def box_centre(box) -> 'tuple[float | None, float | None]':
    if box is None:
        return (None, None)
    try:
        values = list(box)
        if len(values) == 4:
            if all((isinstance(value, (int, float)) for value in values)):
                return (float(values[0]) + float(values[2])) / 2.0, (float(values[1]) + float(values[3])) / 2.0
        xs = [float(point[0]) for point in values]
        ys = [float(point[1]) for point in values]
        if not xs or not ys:
            return (None, None)
        return sum(xs) / len(xs), sum(ys) / len(ys)
    except (TypeError, ValueError, IndexError):
        return (None, None)

def extract_ocr_entries(result) -> 'list[tuple[str, float | None, float | None]]':
    '''Return recognised text and its centre in the OCR crop.'''

    texts = getattr(result, 'txts', None)
    boxes = getattr(result, 'boxes', None)
    if texts is not None:
        entries = []
        for index, value in enumerate(texts):
            if not value:
                continue
            box = boxes[index] if boxes is not None and index < len(boxes) else None
            centre_x, centre_y = box_centre(box)
            entries.append((str(value), centre_x, centre_y))
        return entries
    payload = result
    if isinstance(payload, tuple) and payload:
        payload = payload[0]
    found = []
    if isinstance(payload, list):
        for row in payload:
            if not isinstance(row, (list, tuple)):
                continue
            if not len(row) >= 2:
                continue
            if isinstance(row[1], str):
                centre_x, centre_y = box_centre(row[0])
                found.append((row[1], centre_x, centre_y))
            elif isinstance(row[1], (list, tuple)) and row[1]:
                centre_x, centre_y = box_centre(row[0])
                found.append((str(row[1][0]), centre_x, centre_y))
    return found

def extract_recognition_batch(result, expected: 'int') -> 'list[tuple[str, float]]':
    '''Return recognition-only results while preserving input-slot order.'''

    values = getattr(result, 'txts', None)
    scores = getattr(result, 'scores', None)
    if values is None:
        return []
    if isinstance(values, str):
        values = [values]
    if isinstance(scores, (int, float)):
        scores = [scores]
    found = []
    for index, value in enumerate(values):
        try:
            score = float(scores[index]) if scores is not None else 1.0
        except (IndexError, TypeError, ValueError):
            score = 0.0
        found.append((str(value or ''), score))
    if len(found) == expected:
        return found
    return []

def match_targets(texts: 'list[str]', known_items: 'set[str] | None'=None) -> 'tuple[list[tuple[str, str, float]], list[str]]':
    known = set(ALL_ITEMS) if known_items is None else set(known_items)
    index = build_name_index(known)
    labels = [label for label in index if not label.startswith('~')]
    matched = []
    rejected = []
    def resolve(label: 'str') -> 'str | None':
        targets = index[label]
        if len(targets) == 1:
            return next(iter(targets))
        plain = label.lstrip('~')
        if plain in targets:
            return plain
        taught = [item for item in targets if re.search('[а-я]', item)]
        if len(taught) == 1:
            return taught[0]
        if known_items is None:
            return sorted(targets)[0]

    for raw in texts:
        cleaned = normalise(raw)
        if not cleaned:
            continue
        if cleaned not in index:
            cyr = cyrillize(cleaned)
            for variant in cyr, ru_stem(cleaned), ru_stem(cyr):
                if not variant in index:
                    continue
                cleaned = variant
                break
            else:
                if cyr != cleaned and re.search('[а-я]', cyr):
                    cleaned = cyr
        if cleaned in index:
            item = resolve(cleaned)
            if item:
                matched.append((raw, item, 1.0))
            else:
                rejected.append(raw)
            continue
        token_matches = [label for label in labels if len(cleaned) >= 4 if cleaned in label.split()]
        if not token_matches:
            if len(cleaned) >= 5 and ' ' not in cleaned:
                token_matches = [label for label in labels if any(len(word) >= 5 and difflib.SequenceMatcher(None, cleaned, word).ratio() >= 0.82 for word in label.split())]
        token_items = {item for label in token_matches for item in index[label]}
        if len(token_items) == 1:
            matched.append((raw, next(iter(token_items)), 0.92))
            continue
        if len(token_items) > 1:
            rejected.append(raw)
            continue
        def similarity(label: 'str') -> 'float':
            ratio = difflib.SequenceMatcher(None, cleaned, label).ratio()
            if len(cleaned) >= 8 and label.endswith(cleaned):
                ratio = max(ratio, 0.9)
            return ratio

        if not labels:
            rejected.append(raw)
            continue
        best = max(labels, key=similarity)
        score = similarity(best)
        item = resolve(best) if score >= 0.82 else None
        if item:
            matched.append((raw, item, score))
            continue
        rejected.append(raw)
        continue
    unique = {}
    for entry in matched:
        if entry[1] not in unique or entry[2] > unique[entry[1]][2]:
            unique[entry[1]] = entry
    return list(unique.values()), rejected

