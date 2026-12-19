'''Automatic mode: continuous scene recognition and tapping.'''

from __future__ import annotations
import time
import cv2
import numpy as np
import dreamscape_bot as _bot
from .constants import POST_TAP_SETTLE_SECONDS, STAGE_END_EMPTY_SCANS, TRANSITION_SCAN_DELAY_SECONDS
from .errors import DreamscapeError
from .maps import MAPS, SOLO_MAP_COUNT
from .names import normalise
from .ocr import match_targets
from .targets import (annotate, detect_layout_y_offset, detect_scene_rect, item_pixel, read_image_targets, read_stage_number, show_matches, stage_completion_visible)
from .scenes import (IMAGE_MATCH_MARGIN, IMAGE_MATCH_MIN, SCENE_CHANGE_LIMIT, SCENE_REFS, SCENES_DIRNAME, ask_user_for_scene, match_scene_by_image, resolve_map_hint, scene_crop, scene_label, scene_similarity)
from .adb import capture_screen, tap_sequence
from .learn import learn_item_coordinate

def run_auto_mode(adb: 'str', serial: 'str', engine: 'RapidOCR', screenshot_path: 'Path', crop_path: 'Path', preview_path: 'Path', tap_delay: 'float', max_rounds: 'int', map_hint: 'str | None', debug: 'bool', fast_ocr: 'bool', timing: 'bool', learned_path: 'Path', learning_enabled: 'bool', one_stage: 'bool', scenes_dir: 'Path | None'=None) -> 'int':
    scenes_dir = scenes_dir or screenshot_path.parent / SCENES_DIRNAME
    print(f'AUTO MODE: {len(MAPS)} maps loaded ({SOLO_MAP_COUNT} solo, {len(MAPS) - SOLO_MAP_COUNT} co-op). Press Ctrl+C to stop.')
    if learning_enabled:
        print(f'Learning enabled: an unknown target on a selected map will open a clickable screenshot and be saved to {learned_path.name}.')
    wait_started = time.monotonic()
    active_scene = resolve_map_hint(map_hint) if map_hint else None
    armed = active_scene is not None
    scene_locked = armed
    low_similarity_scans = 0
    last_wait_notice = time.monotonic()
    targets_seen = False
    if active_scene:
        print(f'Map selected: {scene_label(active_scene)}. Waiting for targets...')
    empty_scans = 0
    stage_tap_rounds = 0
    total_tap_rounds = 0
    completed_stages = 0
    attempts = {}
    scan_count = 0
    capture_seconds = 0.0
    ocr_seconds = 0.0
    scan_modes = []
    reported_layout_y_offset = None
    touch_profile = None
    while True:
        scan_started = time.perf_counter()
        png_data = capture_screen(adb, serial)
        capture_finished = time.perf_counter()
        image = cv2.imdecode(np.frombuffer(png_data, dtype=np.uint8), cv2.IMREAD_COLOR)
        if image is None:
            raise DreamscapeError('Unable to decode the ADB screenshot.')
        height, width = image.shape[:2]
        detected_scene_rect = detect_scene_rect(image)
        layout_y_offset = detect_layout_y_offset(image)
        layout_transform = detected_scene_rect or layout_y_offset
        if reported_layout_y_offset is None or abs(layout_y_offset - reported_layout_y_offset) > 2:
            if layout_y_offset:
                print(f'Screen layout calibrated: vertical offset {layout_y_offset:+d}px.')
            reported_layout_y_offset = layout_y_offset
        texts, matches, rejected, inactive_items, ocr_mode = read_image_targets(image, engine, crop_path, active_scene['items'] if active_scene else None, save_crop=debug, fast_ocr=fast_ocr, layout_y_offset=layout_transform, target_rows=2 if active_scene and active_scene['coop'] else 1)
        ocr_finished = time.perf_counter()
        if _bot.STOP_EVENT is not None and _bot.STOP_EVENT.is_set():
            raise KeyboardInterrupt
        if _bot.MANUAL_LEARN is not None and active_scene is not None:
            if armed:
                wanted = _bot.MANUAL_LEARN([text for text in texts if normalise(text)])
                if wanted:
                    label = normalise(wanted)
                    matched_item = next((item for raw, item, _ in matches if raw == wanted), None)
                    try:
                        touch_profile = learn_item_coordinate(adb, serial, active_scene, matched_item or label, image, width, height, layout_transform, learned_path, touch_profile)
                    except DreamscapeError as exc:
                        print(f'  Обучение отменено: {exc}')
                    attempts.clear()
                    continue
        scan_count += 1
        capture_seconds += capture_finished - scan_started
        ocr_seconds += ocr_finished - capture_finished
        scan_modes.append(ocr_mode)
        all_safe_matches = [match for match in matches if match[2] >= 0.82]
        safe_matches = [match for match in all_safe_matches if match[1] not in inactive_items]
        frame_visible = detected_scene_rect is not None or len(all_safe_matches) >= 2
        panel_ready = len(all_safe_matches) + len(rejected) >= 3
        if not armed:
            crop = scene_crop(image, layout_transform) if frame_visible else None
            image_scene, best_score, second_score = match_scene_by_image(crop)
            how = ''
            if image_scene is not None and panel_ready and best_score >= IMAGE_MATCH_MIN and best_score - second_score >= IMAGE_MATCH_MARGIN:
                active_scene = image_scene
                how = f'по картинке ({best_score:.0%})'
                if best_score < 0.9:
                    _bot.save_scene_ref(scenes_dir, active_scene, crop)
            else:
                if not panel_ready or not frame_visible:
                    if time.monotonic() - last_wait_notice > 90:
                        print('Жду экран с предметами (откройте этап и нажмите старт)...')
                        last_wait_notice = time.monotonic()
                    time.sleep(0.1)
                    continue
                stage_number, stage_texts = read_stage_number(image, engine, layout_transform)
                label_texts = [text for text in texts if normalise(text)]
                candidates = []
                partial = []
                for scene in MAPS:
                    if scene['coop']:
                        continue
                    scene_matches, _ = match_targets(label_texts, scene['items'])
                    if len(scene_matches) >= 3:
                        candidates.append(scene)
                    elif len(scene_matches) == 2:
                        partial.append(scene)
                if len(candidates) == 1:
                    active_scene = candidates[0]
                    how = 'по названиям предметов'
                elif not candidates:
                    candidates = partial
                if active_scene is None:
                    print('  Подписи:', texts)
                    active_scene = ask_user_for_scene(candidates, texts, crop)
                    if active_scene is None:
                        time.sleep(1.0)
                        continue
                    how = 'выбрана вручную'
                _bot.save_scene_ref(scenes_dir, active_scene, crop)
            armed = True
            scene_locked = True
            targets_seen = True
            low_similarity_scans = 0
            print(f'Карта определена {how}: {scene_label(active_scene)}; экран {width} x {height}. Автоклик включён.')
            attempts.clear()
            continue
        assert active_scene is not None
        if map_hint is None and panel_ready and detected_scene_rect is not None:
            similarity = scene_similarity(scene_crop(image, layout_transform), active_scene)
            if similarity is not None and similarity < SCENE_CHANGE_LIMIT:
                low_similarity_scans += 1
                if low_similarity_scans >= 3:
                    print(f'Сцена сменилась ({similarity:.0%} похожести). Определяю карту заново...')
                    active_scene = None
                    armed = False
                    scene_locked = False
                    targets_seen = False
                    low_similarity_scans = 0
                    attempts.clear()
                    continue
            else:
                low_similarity_scans = 0
        elif map_hint is not None and panel_ready and detected_scene_rect is not None and not SCENE_REFS.get(active_scene['id']):
            _bot.save_scene_ref(scenes_dir, active_scene, scene_crop(image, layout_transform))
        assert active_scene is not None
        expected_slots = 6 if active_scene['coop'] else 3
        unknown_names = []
        for raw in rejected:
            value = normalise(raw)
            if len(value) >= 3 and value not in unknown_names:
                unknown_names.append(value)
        unknown_names = [name for name in unknown_names if name not in active_scene['items']]
        can_learn_unknown = learning_enabled and scene_locked and len(unknown_names) >= 1 and len(all_safe_matches) + len(rejected) == expected_slots
        if can_learn_unknown:
            new_item = unknown_names[0]
            print(f'New target recognised on {scene_label(active_scene)}: {new_item.title()!r}. Starting coordinate learning.')
            try:
                touch_profile = learn_item_coordinate(adb, serial, active_scene, new_item, image, width, height, layout_transform, learned_path, touch_profile)
            except DreamscapeError as exc:
                print(f'  Learning failed: {exc}. Continuing to watch the stage.')
                time.sleep(1.0)
            attempts.clear()
            scan_count = 0
            capture_seconds = 0.0
            ocr_seconds = 0.0
            scan_modes.clear()
            time.sleep(0.08)
            continue
        if not safe_matches:
            if not targets_seen:
                time.sleep(0.1)
                continue
            if all_safe_matches:
                empty_scans = 0
                time.sleep(0.08)
                continue
            empty_scans += 1
            if empty_scans % 3:
                time.sleep(TRANSITION_SCAN_DELAY_SECONDS)
                continue
            completion_visible, completion_texts = stage_completion_visible(image, engine)
            if completion_visible:
                completed_stages += 1
                print(f'Stage {completed_stages} complete: {stage_tap_rounds} tap rounds. ' + ('Stopping.' if one_stage else 'Waiting for the next stage...'))
                if completion_texts:
                    print('  Completion OCR:', completion_texts)
                if one_stage:
                    return 0
                targets_seen = False
                empty_scans = 0
                stage_tap_rounds = 0
                attempts.clear()
                if map_hint is None:
                    active_scene = None
                    armed = False
                    scene_locked = False
                    wait_started = time.monotonic()
                scan_count = 0
                capture_seconds = 0.0
                ocr_seconds = 0.0
                scan_modes.clear()
                time.sleep(0.25)
                continue
            if empty_scans >= STAGE_END_EMPTY_SCANS:
                print('  Targets are temporarily unreadable, but no completion screen is visible. Continuing to wait...')
                empty_scans = 0
            time.sleep(TRANSITION_SCAN_DELAY_SECONDS)
            continue
        targets_seen = True
        empty_scans = 0
        signature = tuple(sorted((item for _, item, _ in safe_matches)))
        attempt_count, last_tap = attempts.get(signature, (0, 0.0))
        now = time.monotonic()
        if attempt_count >= 2:
            if now - last_tap > 1.5:
                if learning_enabled and scene_locked and safe_matches:
                    correction_item = safe_matches[0][1]
                    print(f'  Two taps did not remove the target {correction_item.title()!r}. Opening coordinate correction.')
                    try:
                        touch_profile = learn_item_coordinate(adb, serial, active_scene, correction_item, image, width, height, layout_transform, learned_path, touch_profile)
                    except DreamscapeError as exc:
                        print(f'  Learning failed: {exc}. Continuing to watch the stage.')
                        time.sleep(1.0)
                    attempts.pop(signature, None)
                    continue
                print('  The same targets remain after three attempts; resetting the retry counter instead of stopping: ' + ', '.join(signature))
                attempts.pop(signature, None)
                time.sleep(0.5)
                continue
            time.sleep(0.12)
            continue
        if attempt_count:
            retry_wait = 0.7 + 0.2 * (attempt_count - 1)
            if now - last_tap < retry_wait:
                time.sleep(0.12)
                continue
        missing = [item for _, item, _ in safe_matches if item not in active_scene['coords']]
        if missing:
            if not learning_enabled:
                raise DreamscapeError(f'No coordinates in {scene_label(active_scene)} for: ' + ', '.join(missing))
            try:
                touch_profile = learn_item_coordinate(adb, serial, active_scene, missing[0], image, width, height, layout_transform, learned_path, touch_profile)
            except DreamscapeError as exc:
                print(f'  Learning failed: {exc}. Continuing to watch the stage.')
                time.sleep(1.0)
            attempts.pop(signature, None)
            scan_count = 0
            capture_seconds = 0.0
            ocr_seconds = 0.0
            scan_modes.clear()
            time.sleep(0.08)
            continue
        stage_tap_rounds += 1
        total_tap_rounds += 1
        if stage_tap_rounds > max_rounds:
            print(f'Reached the safety limit of {max_rounds} tap rounds; resetting the counter and continuing.')
            stage_tap_rounds = 1
        if debug:
            annotate(image, safe_matches, active_scene['coords'], preview_path, layout_transform)
        print(f'Tap round {stage_tap_rounds} (total {total_tap_rounds}): {', '.join((item for _, item, _ in safe_matches))}')
        if inactive_items:
            print('  Already found, not tapped again:', ', '.join(sorted(inactive_items)))
        show_matches(safe_matches, width, height, active_scene['coords'], layout_transform)
        if rejected:
            print('  Ignored OCR text:', rejected)
        points = [item_pixel(width, height, active_scene['coords'][item], layout_transform) for _, item, _ in safe_matches]
        tap_started = time.perf_counter()
        tap_sequence(adb, serial, points, tap_delay)
        tap_seconds = time.perf_counter() - tap_started
        attempts[signature] = attempt_count + 1, time.monotonic()
        settle_seconds = max(POST_TAP_SETTLE_SECONDS, tap_delay)
        time.sleep(settle_seconds)
        if timing:
            mode_summary = '/'.join(dict.fromkeys(scan_modes))
            print(f'  Timing: {scan_count} scan(s), capture {capture_seconds:.2f}s, OCR {ocr_seconds:.2f}s [{mode_summary}], taps {tap_seconds:.2f}s, settle {settle_seconds:.2f}s')
        scan_count = 0
        capture_seconds = 0.0
        ocr_seconds = 0.0
        scan_modes.clear()
