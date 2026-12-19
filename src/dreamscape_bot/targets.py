'''Game screen layout detection and target reading.'''

from __future__ import annotations
import re
import cv2
import numpy as np
from .constants import (ACTIVE_BUTTON_RED_LIMIT, COOP_TARGET_TEXT_RECT, FAST_REC_MIN_CONFIDENCE, REFERENCE_HEIGHT, REFERENCE_SCENE_TOP_BORDER_Y, REFERENCE_WIDTH, SCENE_RECT, STAGE_TEXT_RECT, TARGET_OCR_SCALE, TARGET_TEXT_RECT)
from .errors import DreamscapeError
from .names import normalise
from .ocr import extract_ocr_entries, extract_ocr_texts, extract_recognition_batch, match_targets

def detect_layout_y_offset(image) -> 'int':
    """Return the current screen's vertical UI shift in screenshot pixels."""

    height, width = image.shape[:2]
    expected = int(round(REFERENCE_SCENE_TOP_BORDER_Y * height / REFERENCE_HEIGHT))
    radius = max(30, int(round(height * 0.14)))
    search_top = max(0, expected - radius)
    search_bottom = min(height, expected + radius + 1)
    x1 = int(round(width * 0.1))
    x2 = int(round(width * 0.9))
    region = image[search_top:search_bottom, x1:x2]
    if region.size == 0:
        return 0
    white = np.all(region >= 235, axis=2)
    scores = white.mean(axis=1)
    candidate_rows = np.flatnonzero(scores >= 0.92)
    if candidate_rows.size == 0:
        return 0
    segments = []
    start = 0
    for index in range(1, len(candidate_rows) + 1):
        if index == len(candidate_rows) or candidate_rows[index] > candidate_rows[index - 1] + 1:
            segments.append(candidate_rows[start:index])
            start = index
    border = min(segments, key=(lambda rows: abs(search_top + float(rows.mean()) - expected)))
    detected = search_top + float(border.mean())
    offset = int(round(detected - expected))
    if abs(offset) > int(round(height * 0.16)):
        return 0
    return offset

def detect_scene_rect(image) -> 'tuple[int, int, int, int] | None':
    """Detect the white scene frame for layouts that scale the UI uniformly.

    BlueStacks' 720 x 1280 layout does not use the independent X/Y scaling of
    the original 930 x 2048 phone screenshot.  Detecting all four frame edges
    gives one reliable transform for the scene, target buttons, and tap points.
    """

    height, width = image.shape[:2]
    white = np.all(image >= 225, axis=2)
    horizontal = white[:, int(width * 0.05):int(width * 0.95)].mean(axis=1)
    vertical = white[int(height * 0.04):int(height * 0.86), :].mean(axis=0)
    def segments(values, threshold: 'float') -> 'list[np.ndarray]':
        indices = np.flatnonzero(values >= threshold)
        if indices.size == 0:
            return []
        output = []
        start = 0
        for index in range(1, len(indices) + 1):
            if index == len(indices) or indices[index] > indices[index - 1] + 1:
                output.append(indices[start:index])
                start = index
        return output

    horizontal_edges = segments(horizontal, 0.65)
    vertical_edges = segments(vertical, 0.65)
    if len(horizontal_edges) < 2 or len(vertical_edges) < 2:
        return None
    top = int(round(float(horizontal_edges[0].mean())))
    bottom = int(round(float(horizontal_edges[-1].mean())))
    left = int(round(float(vertical_edges[0].mean())))
    right = int(round(float(vertical_edges[-1].mean())))
    if right - left < width * 0.55 or bottom - top < height * 0.55 or top > height * 0.13 or bottom > height * 0.9:
        return None
    scale_x = (right - left) / (SCENE_RECT[2] - SCENE_RECT[0])
    scale_y = (bottom - top) / (SCENE_RECT[3] - SCENE_RECT[1])
    if not 0.8 <= scale_x / max(scale_y, 1e-6) <= 1.2:
        return
    return left, top, right, bottom

def scaled_rect(width: 'int', height: 'int', rect: 'tuple[int, int, int, int]', layout_y_offset: 'int | tuple[int, int, int, int]'=0):
    if isinstance(layout_y_offset, tuple):
        scene_left, scene_top, scene_right, scene_bottom = layout_y_offset
        ref_left, ref_top, ref_right, ref_bottom = SCENE_RECT
        sx = (scene_right - scene_left) / max(1, ref_right - ref_left)
        sy = (scene_bottom - scene_top) / max(1, ref_bottom - ref_top)
        left, top, right, bottom = rect
        return int(round(scene_left + (left - ref_left) * sx)), int(round(scene_top + (top - ref_top) * sy)), int(round(scene_left + (right - ref_left) * sx)), int(round(scene_top + (bottom - ref_top) * sy))
    sx = width / REFERENCE_WIDTH
    sy = height / REFERENCE_HEIGHT
    left, top, right, bottom = rect
    return int(round(left * sx)), int(round(top * sy)) + layout_y_offset, int(round(right * sx)), int(round(bottom * sy)) + layout_y_offset

def item_pixel(width: 'int', height: 'int', percent: 'tuple[float, float]', layout_y_offset: 'int'=0):
    left, top, right, bottom = scaled_rect(width, height, SCENE_RECT, layout_y_offset)
    px, py = percent
    x = int(round(left + (right - left) * px / 100.0))
    y = int(round(top + (bottom - top) * py / 100.0))
    return x, y

def annotate(image, matches: 'list[tuple[str, str, float]]', coords: 'dict[str, tuple[float, float]]', output_path: 'Path', layout_y_offset: 'int'=0):
    height, width = image.shape[:2]
    result = image.copy()
    for raw, item, score in matches:
        if item not in coords:
            continue
        x, y = item_pixel(width, height, coords[item], layout_y_offset)
        radius = max(18, int(round(width * 0.025)))
        cv2.circle(result, (x, y), radius, (0, 255, 0), 5)
        label = f'{item} ({score:.0%})'
        cv2.putText(result, label, (max(5, x - 90), max(30, y - radius - 12)), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 0, 0), 5, cv2.LINE_AA)
        cv2.putText(result, label, (max(5, x - 90), max(30, y - radius - 12)), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 255, 0), 2, cv2.LINE_AA)
        continue
    if not cv2.imwrite(str(output_path), result):
        raise DreamscapeError(f'Unable to save {output_path}')

def active_target_slots(crop, rows: 'int'=1) -> 'list[bool]':
    '''Detect active buttons in a 1 x 3 solo or 2 x 3 co-op grid.'''

    height, width = crop.shape[:2]
    active = []
    for row in range(rows):
        row_top = row * height / rows
        row_bottom = (row + 1) * height / rows
        row_height = row_bottom - row_top
        for column in range(3):
            slot_left = column * width / 3.0
            slot_right = (column + 1) * width / 3.0
            x1 = int(round(slot_left + (slot_right - slot_left) * 0.1))
            x2 = int(round(slot_right - (slot_right - slot_left) * 0.1))
            y1 = int(round(row_top + row_height * 0.14))
            y2 = int(round(row_top + row_height * 0.34))
            sample = crop[y1:y2, x1:x2]
            if sample.size == 0:
                active.append(True)
                continue
            mean_red = float(cv2.mean(sample[:, :, 2])[0])
            active.append(mean_red < ACTIVE_BUTTON_RED_LIMIT)
            continue
        continue
    return active

def inactive_items_from_entries(entries: 'list[tuple[str, float | None, float | None]]', matches: 'list[tuple[str, str, float]]', active_slots: 'list[bool]', crop_width: 'int', crop_height: 'int', rows: 'int') -> 'set[str]':
    inactive = set()
    used_entries = set()
    for raw, item, _ in matches:
        entry_index = next((index for index, (text, _, _) in enumerate(entries) if index not in used_entries and text == raw), None)
        if entry_index is None:
            continue
        used_entries.add(entry_index)
        _, centre_x, centre_y = entries[entry_index]
        if centre_x is None or centre_y is None:
            fallback_slot = min(len(active_slots) - 1, entry_index)
            row = fallback_slot // 3
            column = fallback_slot % 3
        else:
            column = min(2, max(0, int(centre_x * 3 / max(1, crop_width))))
            row = min(rows - 1, max(0, int(centre_y * rows / max(1, crop_height))))
        slot = row * 3 + column
        if active_slots[slot]:
            continue
        inactive.add(item)
        continue
    return inactive

def active_rejected_from_entries(entries: 'list[tuple[str, float | None, float | None]]', rejected: 'list[str]', active_slots: 'list[bool]', crop_width: 'int', crop_height: 'int', rows: 'int') -> 'list[str]':
    '''Discard OCR mistakes read from already-crossed target buttons.'''

    active_rejected = []
    used_entries = set()
    for raw in rejected:
        entry_index = next((index for index, (text, _, _) in enumerate(entries) if index not in used_entries and text == raw), None)
        if entry_index is None:
            continue
        used_entries.add(entry_index)
        _, centre_x, centre_y = entries[entry_index]
        if centre_x is None or centre_y is None:
            slot = min(len(active_slots) - 1, entry_index)
        else:
            column = min(2, max(0, int(centre_x * 3 / max(1, crop_width))))
            row = min(rows - 1, max(0, int(centre_y * rows / max(1, crop_height))))
            slot = row * 3 + column
        if not active_slots[slot]:
            continue
        active_rejected.append(raw)
        continue
    return active_rejected

def fast_target_entries(crop, engine: 'RapidOCR', rows: 'int'=1) -> 'tuple[list[tuple[str, float, float]], bool]':
    '''Recognise a fixed 1 x 3 solo or 2 x 3 co-op target grid.'''

    height, width = crop.shape[:2]
    buttons = []
    for row in range(rows):
        row_top = row * height / rows
        row_bottom = (row + 1) * height / rows
        row_height = row_bottom - row_top
        for column in range(3):
            slot_left = column * width / 3.0
            slot_right = (column + 1) * width / 3.0
            slot_width = slot_right - slot_left
            x1 = int(round(slot_left + slot_width * 0.03))
            x2 = int(round(slot_right - slot_width * 0.03))
            y1 = int(round(row_top + row_height * 0.14))
            y2 = int(round(row_bottom - row_height * 0.14))
            button = crop[y1:y2, x1:x2]
            if button.size == 0:
                return [], False
            buttons.append(cv2.resize(button, None, fx=TARGET_OCR_SCALE, fy=TARGET_OCR_SCALE, interpolation=cv2.INTER_CUBIC))
            continue
        continue
    try:
        result = engine.recognize_txt(buttons)
        recognised = extract_recognition_batch(result, len(buttons))
    except (AttributeError, RuntimeError, TypeError, ValueError):
        return [], False
    entries = []
    for slot, (text, confidence) in enumerate(recognised):
        if not text or confidence < FAST_REC_MIN_CONFIDENCE:
            continue
        row = slot // 3
        column = slot % 3
        entries.append((text, (column + 0.5) * width / 3.0, (row + 0.5) * height / rows))
    return entries, len(entries) == rows * 3

def read_image_targets(image, engine: 'RapidOCR', crop_path: 'Path', known_items: 'set[str] | None'=None, save_crop: 'bool'=True, fast_ocr: 'bool'=True, layout_y_offset: 'int'=0, target_rows: 'int'=1):
    height, width = image.shape[:2]
    left, top, right, bottom = scaled_rect(width, height, COOP_TARGET_TEXT_RECT if target_rows == 2 else TARGET_TEXT_RECT, layout_y_offset)
    left = max(0, left)
    top = max(0, top)
    right = min(width, right)
    bottom = min(height, bottom)
    crop = image[top:bottom, left:right]
    if crop.size == 0:
        raise DreamscapeError('The target-text crop is empty; unexpected screen dimensions.')
    if save_crop:
        cv2.imwrite(str(crop_path), crop)
    active_slots = active_target_slots(crop, target_rows)
    mode = 'full'
    entries = []
    fast_entries = []
    if fast_ocr:
        fast_entries, reliable = fast_target_entries(crop, engine, target_rows)
        fast_texts = [text for text, _, _ in fast_entries]
        fast_matches, fast_rejected = match_targets(fast_texts, known_items)
        reliable = reliable and len(fast_matches) == target_rows * 3 and all((score >= 0.82 for _, _, score in fast_matches))
        if reliable:
            texts = fast_texts
            matches = fast_matches
            rejected = fast_rejected
            mode = 'fast'
    if mode == 'full':
        prepared = cv2.resize(crop, None, fx=TARGET_OCR_SCALE, fy=TARGET_OCR_SCALE, interpolation=cv2.INTER_CUBIC)
        ocr_result = engine(prepared)
        entries = extract_ocr_entries(ocr_result)
        entries = [(text, centre_x / TARGET_OCR_SCALE if centre_x is not None else None, centre_y / TARGET_OCR_SCALE if centre_y is not None else None) for text, centre_x, centre_y in entries]
        existing = {normalise(text) for text, _, _ in entries}
        for entry in fast_entries:
            if normalise(entry[0]) not in existing:
                entries.append(entry)
                existing.add(normalise(entry[0]))
        texts = [text for text, _, _ in entries]
        matches, rejected = match_targets(texts, known_items)
        if fast_ocr:
            mode = 'fallback+partial' if fast_entries else 'fallback'
    inactive_items = inactive_items_from_entries(entries, matches, active_slots, crop.shape[1], crop.shape[0], target_rows)
    rejected = active_rejected_from_entries(entries, rejected, active_slots, crop.shape[1], crop.shape[0], target_rows)
    return texts, matches, rejected, inactive_items, mode

def read_stage_number(image, engine: 'RapidOCR', layout_y_offset: 'int'=0) -> 'tuple[int | None, list[str]]':
    height, width = image.shape[:2]
    left, top, right, bottom = scaled_rect(width, height, STAGE_TEXT_RECT, layout_y_offset)
    left = max(0, left)
    top = max(0, top)
    right = min(width, right)
    bottom = min(height, bottom)
    crop = image[top:bottom, left:right]
    if crop.size == 0:
        return None, []
    texts = extract_ocr_texts(engine(crop))
    combined = ' '.join(texts)
    match = re.search('(?:stage\\s*)?\\d+\\s*[-‐‑‒–—]\\s*(\\d+)', combined, re.IGNORECASE)
    if match:
        return int(match.group(1)), texts
    return None, texts

def stage_completion_visible(image, engine: 'RapidOCR') -> 'tuple[bool, list[str]]':
    '''Confirm completion from the large result/reward overlay text.'''

    height, width = image.shape[:2]
    crop = image[int(height * 0.12):int(height * 0.78), 0:width]
    if crop.size == 0:
        return False, []
    texts = extract_ocr_texts(engine(crop))
    combined = normalise(' '.join(texts))
    complete = any((phrase in combined for phrase in ('all items found', 'you ve got more rewards', 'you got more rewards', 'clear this chapter to claim rewards', 'все предметы найдены', 'предметы найдены', 'больше наград', 'получите награды', 'получить награды', 'пройдите главу')))
    return complete, texts

def show_matches(matches, width: 'int', height: 'int', coords: 'dict[str, tuple[float, float]]', layout_y_offset: 'int'=0):
    for raw, item, score in matches:
        if item in coords:
            x, y = item_pixel(width, height, coords[item], layout_y_offset)
            location = f'({x}, {y})'
        else:
            location = 'coordinate unavailable'
        print(f'  {raw!r} -> {item!r}: {location}, confidence {score:.0%}')

