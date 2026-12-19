'''Command line interface of the Dreamscape bot.'''

from __future__ import annotations
import argparse
import sys
import cv2
from pathlib import Path
import dreamscape_bot as _bot
from .constants import LEARNED_COORDINATES_FILENAME
from .errors import DreamscapeError
from .names import RU_NAMES_FILENAME, load_ru_names
from .ocr import create_ocr_engine
from .targets import (annotate, detect_layout_y_offset, detect_scene_rect, read_image_targets, read_stage_number, show_matches)
from .scenes import (CUSTOM_MAPS_FILENAME, SCENE_REFS, SCENES_DIRNAME, load_custom_maps, load_scene_refs, print_map_list, resolve_map_hint, scene_label, select_scene)
from .learn import load_learned_coordinates
from .adb import capture_screen, choose_device, find_adb
from .auto import run_auto_mode

def main() -> 'int':
    parser = argparse.ArgumentParser(description='Dreamscape Memory OCR helper for mapped solo and co-op Season 2-5 scenes.')
    parser.add_argument('map_name', nargs='?', help='Optional short map name or number (for example: Museum or 23)')
    parser.add_argument('--serial', help='ADB serial, for example 192.168.31.17:33367')
    parser.add_argument('--lang', choices=('ru', 'en'), default='ru', help='Language of the in-game target labels (default: ru)')
    parser.add_argument('--image', type=Path, help='Use an existing screenshot instead of ADB')
    parser.add_argument('--auto', action='store_true', help='Tap targets continuously across stages until Ctrl+C')
    parser.add_argument('--map', dest='map_hint', help='Select a WoSTools scene by number, full name, or unique name fragment')
    parser.add_argument('--list-maps', action='store_true', help='Print numbered WoSTools map names and exit')
    parser.add_argument('--debug', action='store_true', help='Save OCR crop and annotated preview during auto mode (slower)')
    parser.add_argument('--full-ocr', action='store_true', help='Disable fast fixed-slot OCR and always use the original full OCR pipeline')
    parser.add_argument('--timing', action='store_true', help='Print capture, OCR, tap, and settle timings for every tap round')
    parser.add_argument('--no-learn', action='store_true', help='Stop instead of learning a missing item coordinate from your next touch')
    parser.add_argument('--tap-delay', type=float, default=0.22, help='Seconds between taps in auto mode (default: 0.22)')
    parser.add_argument('--tap-random', nargs=2, type=float, metavar=('MIN', 'MAX'), help='Random pause between taps in seconds, e.g. --tap-random 0.5 0.9')
    parser.add_argument('--max-rounds', type=int, default=40, help='Per-stage safety limit for tap attempts, including retries (default: 40)')
    parser.add_argument('--one-stage', action='store_true', help='Exit successfully after completing one stage')
    args = parser.parse_args()
    if args.map_hint and args.map_name:
        raise DreamscapeError('Specify the map either positionally or with --map, not both.')
    args.map_hint = args.map_hint or args.map_name
    if args.list_maps:
        print_map_list()
        return 0
    if args.auto and args.image:
        raise DreamscapeError('--auto cannot be combined with --image.')
    if args.tap_random:
        low, high = sorted(args.tap_random)
        if low < 0.05:
            raise DreamscapeError('--tap-random MIN must be at least 0.05 seconds.')
        _bot.TAP_RANDOM_RANGE = low, high
        print(f'Случайная пауза между нажатиями: {low:.2f}–{high:.2f} сек.')
    if args.tap_delay < 0.12:
        raise DreamscapeError('--tap-delay must be at least 0.12 seconds.')
    if not 1 <= args.max_rounds <= 100:
        raise DreamscapeError('--max-rounds must be between 1 and 100.')
    if getattr(sys, 'frozen', False):
        script_dir = Path(sys.executable).resolve().parent
    else:
        script_dir = Path.cwd()
    screenshot_path = script_dir / 'dreamscape-live.png'
    crop_path = script_dir / 'dreamscape-targets.png'
    preview_path = script_dir / 'dreamscape-preview.png'
    learned_path = script_dir / LEARNED_COORDINATES_FILENAME
    load_custom_maps(script_dir / CUSTOM_MAPS_FILENAME)
    ru_count = load_ru_names(script_dir / RU_NAMES_FILENAME)
    if ru_count:
        print(f'Русский словарь: {ru_count} названий.')
    scenes_dir = script_dir / SCENES_DIRNAME
    refs_count = load_scene_refs(scenes_dir)
    print(f'Картинок карт: {refs_count} ({len(SCENE_REFS)} карт) в папке {SCENES_DIRNAME}.')
    learned_count = load_learned_coordinates(learned_path)
    if learned_count:
        print(f'Loaded {learned_count} learned coordinate(s) from {learned_path.name}.')
    adb = None
    serial = None
    if args.image:
        screenshot_path = args.image.resolve()
        print(f'Using screenshot: {screenshot_path}')
    else:
        adb = find_adb(script_dir)
        serial = choose_device(adb, args.serial)
        print(f'ADB device: {serial}')
    print('Starting OCR (the first run may take a few seconds)...')
    engine = create_ocr_engine(args.lang)
    if args.auto:
        assert adb is not None and serial is not None
        return run_auto_mode(adb, serial, engine, screenshot_path, crop_path, preview_path, args.tap_delay, args.max_rounds, args.map_hint, args.debug, not args.full_ocr, args.timing, learned_path, not args.no_learn, args.one_stage, scenes_dir)
    if not args.image:
        assert adb is not None and serial is not None
        capture_screen(adb, serial, screenshot_path)
        print(f'Screenshot saved: {screenshot_path.name}')
    image = cv2.imread(str(screenshot_path), cv2.IMREAD_COLOR)
    if image is None:
        raise DreamscapeError(f'Unable to open screenshot: {screenshot_path}')
    height, width = image.shape[:2]
    print(f'Screenshot size: {width} x {height}')
    detected_scene_rect = detect_scene_rect(image)
    layout_y_offset = detect_layout_y_offset(image)
    layout_transform = detected_scene_rect or layout_y_offset
    if layout_y_offset:
        print(f'Screen layout calibrated: vertical offset {layout_y_offset:+d}px.')
    hinted_scene = resolve_map_hint(args.map_hint) if args.map_hint else None
    texts, matches, rejected, _, ocr_mode = read_image_targets(image, engine, crop_path, known_items=hinted_scene['items'] if hinted_scene else None, fast_ocr=not args.full_ocr, layout_y_offset=layout_transform, target_rows=2 if hinted_scene and hinted_scene['coop'] else 1)
    print('OCR text:', texts or 'nothing recognised')
    print('Target OCR mode:', ocr_mode)
    if rejected:
        print('Unmatched OCR text:', rejected)
    safe_matches = [match for match in matches if match[2] >= 0.82]
    if len(safe_matches) < 3:
        annotate(image, safe_matches, {}, preview_path, layout_y_offset)
        print(f'Preview saved: {preview_path.name}')
        print('TEST NOT PASSED: fewer than three targets were recognised. Make sure the game is in English and the target buttons are visible.')
        return 2
    stage_number, stage_texts = read_stage_number(image, engine, layout_transform)
    target_names = {item for _, item, _ in safe_matches}
    scene, ignored_stage = select_scene(target_names, stage_number, args.map_hint)
    print('Recognised scene:', scene_label(scene))
    if stage_texts:
        print('Stage OCR:', stage_texts)
    if ignored_stage:
        print('Warning: the stage number did not match the reference and was ignored.')
    print('Matched items:')
    show_matches(safe_matches, width, height, scene['coords'], layout_transform)
    missing = target_names - set(scene['coords'])
    if missing:
        raise DreamscapeError('Scene recognised, but coordinates are not mapped yet for: ' + ', '.join(sorted(missing)))
    annotate(image, safe_matches, scene['coords'], preview_path, layout_transform)
    print(f'Preview saved: {preview_path.name}')
    print('TEST PASSED: scene and three targets found. No taps were sent to the phone.')
    return 0
