'''Scene references, custom maps and scene selection.'''

from __future__ import annotations
import json
import cv2
import numpy as np
import dreamscape_bot as _bot
from .constants import SCENE_RECT
from .errors import DreamscapeError
from .maps import MAPS, SOLO_MAPS
from .names import normalise
from .targets import detect_scene_rect, scaled_rect

SIGNATURE_SIZE = (60, 96)
IMAGE_MATCH_MIN = 0.8
IMAGE_MATCH_MARGIN = 0.06
SCENE_CHANGE_LIMIT = 0.55
MAX_REFS_PER_MAP = 3
SCENE_REFS: dict[str, list] = {}
SCENE_REF_FILES: dict[str, list] = {}
IMAGE_SUFFIXES = ('.png', '.jpg', '.jpeg', '.webp', '.bmp')
def create_custom_map(cards_dir: 'Path', name: 'str | None'=None) -> 'dict':
    '''Create cards/custom-N/ (metadata.json + empty cords/coords.json) and add the scene to MAPS.'''

    from datetime import date
    cards_dir.mkdir(parents=True, exist_ok=True)
    used = {scene['id'] for scene in MAPS}
    try:
        used.update(entry.name for entry in cards_dir.iterdir() if entry.is_dir())
    except OSError:
        pass
    number = 1
    while f'custom-{number}' in used:
        number += 1
    map_id = f'custom-{number}'
    scene_dir = cards_dir / map_id
    (scene_dir / 'cords').mkdir(parents=True)
    next_order = 0
    for entry in sorted(cards_dir.iterdir()):
        if not entry.is_dir():
            continue
        try:
            order = json.loads((entry / 'metadata.json').read_text(encoding='utf-8-sig')).get('order')
        except (OSError, ValueError):
            continue
        if isinstance(order, int):
            next_order = max(next_order, order + 1)
    metadata = {'id': map_id,
                'name': name or f'Новая карта {number}',
                'season': None,
                'coop': None,
                'origin': 'custom',
                'order': next_order,
                'images': [],
                'stages': [],
                'items': [],
                'items_without_coords': [],
                'stats': {'base_file': 0, 'override': 0, 'learned': 0, 'unified': 0, 'conflicts': 0, 'merged_aliases': 0},
                'conflicts': [],
                'merged_aliases': [],
                'review': [],
                'generated': {'date': date.today().isoformat(), 'tool': 'manual', 'coordinate_system': 'percents of the scene region (SCENE_RECT)'}}
    (scene_dir / 'metadata.json').write_text(json.dumps(metadata, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    (scene_dir / 'cords' / 'coords.json').write_text(json.dumps({}, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    scene = {'id': map_id, 'name': metadata['name'], 'season': 0, 'coop': False, 'coords': {}, 'stages': [], 'items': set()}
    MAPS.append(scene)
    return scene

def scene_crop(image, layout_transform):
    height, width = image.shape[:2]
    left, top, right, bottom = scaled_rect(width, height, SCENE_RECT, layout_transform)
    inset_x = int((right - left) * 0.03)
    inset_y = int((bottom - top) * 0.03)
    left, right = max(0, left + inset_x), min(width, right - inset_x)
    top, bottom = max(0, top + inset_y), min(height, bottom - inset_y)
    crop = image[top:bottom, left:right]
    if crop.size:
        return crop

def scene_signature(crop):
    small = cv2.resize(crop, SIGNATURE_SIZE, interpolation=cv2.INTER_AREA)
    small = cv2.GaussianBlur(small, (5, 5), 1.5)
    lab = cv2.cvtColor(small, cv2.COLOR_BGR2LAB).astype(np.float32)
    channels = []
    for index in range(3):
        channel = lab[:, :, index]
        channel = channel - float(channel.mean())
        std = float(channel.std())
        channels.append(channel / std if std > 1.0 else channel * 0.0)
    return np.stack(channels, axis=2)

def signature_similarity(a, b) -> 'float':
    weights = (0.6, 0.2, 0.2)
    return float(sum((w * float(np.mean(a[:, :, i] * b[:, :, i])) for i, w in enumerate(weights))))

def load_scene_refs(cards_dir: 'Path') -> 'int':
    '''Scene pictures live in the map's own folder: cards/<id>/*.png (the folder is the id).'''

    SCENE_REFS.clear()
    SCENE_REF_FILES.clear()
    loaded = 0
    for scene in MAPS:
        scene_dir = cards_dir / scene['id']
        if not scene_dir.is_dir():
            continue
        for path in sorted(scene_dir.iterdir()):
            if path.suffix.lower() not in IMAGE_SUFFIXES:
                continue
            image = cv2.imdecode(np.fromfile(str(path), dtype=np.uint8), cv2.IMREAD_COLOR)
            if image is None:
                continue
            rect = detect_scene_rect(image)
            crop = scene_crop(image, rect) if rect is not None else image
            if crop is None:
                continue
            SCENE_REFS.setdefault(scene['id'], []).append(scene_signature(crop))
            SCENE_REF_FILES.setdefault(scene['id'], []).append(path)
            loaded += 1
            continue
    return loaded

def save_scene_ref(cards_dir: 'Path', scene: 'dict', crop) -> 'bool':
    '''Save a scene picture into the map folder: <id>.png, then <id>__2.png, <id>__3.png (limit counted by files on disk).'''

    if crop is None:
        return False
    scene_dir = cards_dir / scene['id']
    try:
        existing = [path.name for path in scene_dir.iterdir() if path.suffix.lower() in IMAGE_SUFFIXES]
    except OSError:
        return False
    if len(existing) >= MAX_REFS_PER_MAP:
        return False
    number = len(existing) + 1
    name = scene['id'] + (f'__{number}' if existing else '') + '.png'
    while (scene_dir / name).exists():
        number += 1
        name = f'{scene['id']}__{number}.png'
    ok, encoded = cv2.imencode('.png', crop)
    if not ok:
        return False
    try:
        (scene_dir / name).write_bytes(encoded.tobytes())
    except OSError:
        return False
    SCENE_REFS.setdefault(scene['id'], []).append(scene_signature(crop))
    SCENE_REF_FILES.setdefault(scene['id'], []).append(scene_dir / name)
    print(f'  Картинка карты сохранена: cards\\{scene['id']}\\{name}')
    return True

def match_scene_by_image(crop) -> 'tuple[dict | None, float, float]':
    if crop is None or not SCENE_REFS:
        return (None, 0.0, 0.0)
    signature = scene_signature(crop)
    scores = []
    for map_id, refs in SCENE_REFS.items():
        if refs:
            scores.append((max((signature_similarity(signature, ref) for ref in refs)), map_id))
    if not scores:
        return (None, 0.0, 0.0)
    scores.sort(reverse=True)
    best, best_id = scores[0]
    second = scores[1][0] if len(scores) > 1 else 0.0
    scene = next((scene for scene in MAPS if scene['id'] == best_id), None)
    return scene, best, second

def scene_similarity(crop, scene: 'dict') -> 'float | None':
    refs = SCENE_REFS.get(scene['id'])
    if crop is None or not refs:
        return None
    signature = scene_signature(crop)
    return max((signature_similarity(signature, ref) for ref in refs))

def ask_user_for_scene(candidates: 'list[dict]', labels: 'list[str] | None'=None, crop=None) -> 'dict | None':
    if _bot.SCENE_PICKER is not None:
        return _bot.SCENE_PICKER(candidates, labels or [], crop)
    options = candidates or sorted(MAPS, key=(lambda scene: (-scene['season'], scene['coop'], scene['name'].casefold())))
    print('\n=== Не могу сам определить карту. Выберите её один раз — дальше узнаю по картинке. ===')
    for index, scene in enumerate(options, 1):
        label = scene_label(scene)
        print(f'  {index:2}. {label}')
    print('   0. Пропустить (подождать и попробовать снова)')
    while True:
        print(f'Номер карты (1-{len(options)}) и Enter:', flush=True)
        try:
            raw = input().strip()
        except EOFError:
            return
        if raw == '0':
            return
        if raw.isdigit():
            if 1 <= int(raw) <= len(options):
                return options[int(raw) - 1]
        print('Неверный номер.', flush=True)
def scene_label(scene: 'dict') -> 'str':
    suffix = ' / co-op' if scene['coop'] else ''
    if not scene['season']:
        return scene['name']
    if f'(Season {scene['season']})' in scene['name']:
        return scene['name'] + (' (co-op)' if scene['coop'] else '')
    return f'{scene['name']} (Season {scene['season']}{suffix})'

def print_map_list():
    number_by_id = {scene['id']: index for index, scene in enumerate(SOLO_MAPS, 1)}
    print('SOLO MAPS (auto-tap):')
    for season in sorted({scene['season'] for scene in MAPS}, reverse=True):
        print(f'\nSeason {season}')
        for scene in MAPS:
            if scene['season'] == season and not scene['coop']:
                print(f'  {number_by_id[scene['id']]:2}. {scene['name']}')
    print('\nCO-OP MAPS (auto-tap; select by name):')
    for season in sorted({scene['season'] for scene in MAPS}, reverse=True):
        names = [scene['name'] for scene in MAPS if scene['season'] == season if scene['coop']]
        print(f'  Season {season}: {', '.join(names)}')
    print('\nExamples: --auto --map 23   or   --auto --map "Museum"   or   --auto --map "Fishing Hut"')

def candidate_scenes(targets: 'set[str]', stage_number: 'int | None') -> 'list[dict]':
    candidates = []
    for scene in MAPS:
        stages = scene['stages']
        if stage_number is not None and stages:
            if 1 <= stage_number <= len(stages):
                groups = [stages[stage_number - 1]]
            else:
                groups = [scene['items']]
        if any((targets <= group for group in groups)):
            candidates.append(scene)
    return candidates

def resolve_map_hint(map_hint: 'str') -> 'dict':
    wanted = normalise(map_hint)
    if wanted.isdigit():
        number = int(wanted)
        if 1 <= number <= len(SOLO_MAPS):
            return SOLO_MAPS[number - 1]
    exact_matches = [scene for scene in MAPS if normalise(scene['id']) == wanted if normalise(scene['name']) == wanted]
    if len(exact_matches) == 1:
        return exact_matches[0]
    prefix_matches = [scene for scene in MAPS if wanted if normalise(scene['name']).startswith(wanted)]
    if len(prefix_matches) == 1:
        return prefix_matches[0]
    partial_matches = [scene for scene in MAPS if wanted if wanted in normalise(scene['name'])]
    if len(partial_matches) != 1:
        raise DreamscapeError(f'Map {map_hint!r} was not found uniquely. Run with --list-maps.')
    return partial_matches[0]

def select_scene(targets: 'set[str]', stage_number: 'int | None', map_hint: 'str | None') -> 'tuple[dict, bool]':
    if map_hint:
        hinted = resolve_map_hint(map_hint)
        if not targets <= hinted['items']:
            raise DreamscapeError(f'Targets do not match the forced map {scene_label(hinted)}.')
        stage_matches = stage_number is not None and hinted['stages'] and 1 <= stage_number <= len(hinted['stages']) and targets <= hinted['stages'][stage_number - 1]
        return hinted, bool(stage_number is not None and not stage_matches)
    candidates = candidate_scenes(targets, stage_number)
    ignored_stage_number = False
    if not candidates and stage_number is not None:
        candidates = candidate_scenes(targets, None)
        ignored_stage_number = bool(candidates)
    if len(candidates) == 1:
        return candidates[0], ignored_stage_number
    if not candidates:
        raise DreamscapeError('No mapped scene contains this target group: ' + ', '.join(sorted(targets)))
    names = ', '.join((scene_label(scene) for scene in candidates))
    raise DreamscapeError('The first target group matches several scenes: ' + names + '. Run again with --map "SCENE NAME".')
