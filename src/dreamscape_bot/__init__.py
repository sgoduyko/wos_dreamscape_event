'''Dreamscape Memory bot: Russian labels + automatic map detection by picture.

Place this file next to adb.exe, switch the game to English, open a mapped
stage, then run it with Python 3.12. Without --auto it only creates an annotated
preview. With --auto it recognises the scene and taps targets continuously.
If WoSTools has no coordinate for an item, the next manual touch teaches it.
Maps are loaded from the external dreamscape_maps/ directory (one folder per scene).
'''

from __future__ import annotations

import subprocess

from .errors import DreamscapeError
from .constants import REFERENCE_WIDTH, REFERENCE_HEIGHT, SCENE_RECT, TARGET_TEXT_RECT, COOP_TARGET_TEXT_RECT, STAGE_TEXT_RECT, REFERENCE_SCENE_TOP_BORDER_Y, ACTIVE_BUTTON_RED_LIMIT, FAST_REC_MIN_CONFIDENCE, TARGET_OCR_SCALE, POST_TAP_SETTLE_SECONDS, TRANSITION_SCAN_DELAY_SECONDS, STAGE_END_EMPTY_SCANS, LEARN_TOUCH_TIMEOUT_SECONDS, LEARNED_COORDINATES_FILENAME
from .maps import COORD_OVERRIDES, find_maps_dir, load_maps, MAPS, ALL_ITEMS, SOLO_MAP_COUNT, SOLO_MAPS
from .names import ALIASES, RU_NAMES_FILENAME, RU_NAMES, EN_TO_RU, load_ru_names, normalise_en, _NAME_INDEX_CACHE, _RU_ENDINGS, _LATIN_TO_CYR, cyrillize, ru_stem, build_name_index, normalise
from .ocr import create_ocr_engine, extract_ocr_texts, box_centre, extract_ocr_entries, extract_recognition_batch, match_targets
from .targets import detect_layout_y_offset, detect_scene_rect, scaled_rect, item_pixel, annotate, active_target_slots, inactive_items_from_entries, active_rejected_from_entries, fast_target_entries, read_image_targets, read_stage_number, stage_completion_visible, show_matches
from .scenes import SCENES_DIRNAME, SIGNATURE_SIZE, IMAGE_MATCH_MIN, IMAGE_MATCH_MARGIN, SCENE_CHANGE_LIMIT, MAX_REFS_PER_MAP, SCENE_REFS, SCENE_REF_FILES, CUSTOM_MAPS_FILENAME, _custom_scene, load_custom_maps, create_custom_map, scene_crop, scene_signature, signature_similarity, load_scene_refs, save_scene_ref, match_scene_by_image, scene_similarity, ask_user_for_scene, scene_label, print_map_list, candidate_scenes, resolve_map_hint, select_scene
from .adb import find_adb, run_adb, choose_device, capture_screen, tap_screen, tap_sequence, discover_touchscreen, wait_for_touch, pixel_to_scene_percent
from .learn import load_learned_coordinates, save_learned_coordinate, _enable_dpi_awareness, pick_point_tk, choose_point_on_screenshot, learn_item_coordinate
from .auto import run_auto_mode
from .cli import main

# Live state: rebound at runtime by the CLI (main) and the GUI (dreamscape_app.py).
# Submodules read it through `import dreamscape_bot as _bot`.
STOP_EVENT = None
POINT_PICKER = None
SCENE_PICKER = None
MANUAL_LEARN = None
TAP_RANDOM_RANGE: tuple[float, float] | None = None
