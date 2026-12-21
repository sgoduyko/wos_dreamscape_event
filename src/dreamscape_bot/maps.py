'''Card-based map data: cards/<map_id>/ = metadata.json + cords/coords.json + *.png.

cards/ is the single source of map data (constitution II, v2.0.0): the bot
reads maps, items, coordinates and scene pictures from there and never from
the legacy files (dreamscape_maps/, dreamscape-learned.json, ...).
'''

from __future__ import annotations
import json
import sys
from pathlib import Path

from .errors import DreamscapeError

CARDS_DIRNAME = 'cards'
CARDS_DIR: 'Path | None' = None


def find_cards_dir() -> 'Path':
    '''Locate the cards directory; raise DreamscapeError if it is missing (no fallback).'''
    candidates = [Path.cwd() / CARDS_DIRNAME]
    if getattr(sys, 'frozen', False):
        # PyInstaller onedir: данные лежат в _internal/ (= sys._MEIPASS).
        meipass = getattr(sys, '_MEIPASS', None)
        if meipass:
            candidates.append(Path(meipass) / CARDS_DIRNAME)
        candidates.append(Path(sys.executable).resolve().parent / CARDS_DIRNAME)
    here = Path(__file__).resolve()
    candidates += [here.parents[2] / CARDS_DIRNAME,
                   here.parents[1] / CARDS_DIRNAME,
                   here.parents[0] / CARDS_DIRNAME]
    for candidate in dict.fromkeys(candidates):
        if _is_cards_dir(candidate):
            return candidate
    raise DreamscapeError('Не найдена папка карт ' + CARDS_DIRNAME + '/ (нужна хотя бы одна папка карты с metadata.json и cords/coords.json). Просмотрено:\n' + '\n'.join('  - ' + str(c) for c in candidates))


def _is_cards_dir(candidate: 'Path') -> 'bool':
    if not candidate.is_dir():
        return False
    for sub in candidate.iterdir():
        if sub.is_dir() and (sub / 'metadata.json').is_file() and (sub / 'cords' / 'coords.json').is_file():
            return True
    return False


def _load_scene_folder(scene_dir: 'Path') -> 'tuple[dict, int | None]':
    '''Validate one cards/<id>/ folder and build the scene dict (same shape as before the migration).'''
    try:
        meta = json.loads((scene_dir / 'metadata.json').read_text(encoding='utf-8-sig'))
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise DreamscapeError(f'Не читается cards/{scene_dir.name}/metadata.json: {exc}') from exc
    if not isinstance(meta, dict) or not isinstance(meta.get('id'), str) or not meta['id']:
        raise DreamscapeError(f'cards/{scene_dir.name}/metadata.json: отсутствует поле "id"')
    if meta['id'] != scene_dir.name:
        raise DreamscapeError(f'cards/{scene_dir.name}/metadata.json: id "{meta["id"]}" не совпадает с именем папки')
    coords_path = scene_dir / 'cords' / 'coords.json'
    try:
        coords_raw = json.loads(coords_path.read_text(encoding='utf-8-sig'))
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise DreamscapeError(f'Не читается cards/{scene_dir.name}/cords/coords.json: {exc}') from exc
    if not isinstance(coords_raw, dict):
        raise DreamscapeError(f'cards/{scene_dir.name}/cords/coords.json: ожидался объект {{предмет: [x, y]}}')
    coords = {}
    for item, value in coords_raw.items():
        if not isinstance(value, (list, tuple)) or len(value) != 2:
            raise DreamscapeError(f'cards/{scene_dir.name}/cords/coords.json: "{item}" — координата не [x, y]')
        try:
            px, py = float(value[0]), float(value[1])
        except (TypeError, ValueError) as exc:
            raise DreamscapeError(f'cards/{scene_dir.name}/cords/coords.json: "{item}" — координата не числа') from exc
        if not (0.0 <= px <= 100.0 and 0.0 <= py <= 100.0):
            raise DreamscapeError(f'cards/{scene_dir.name}/cords/coords.json: "{item}" — координата вне 0–100: {value!r}')
        coords[item] = (px, py)
    stage_list = meta.get('stages', [])
    stages = [set(str(i) for i in stage.get('items', [])) for stage in stage_list if isinstance(stage, dict)]
    items = set(str(i) for i in meta.get('items', []) if isinstance(i, str))
    items.update(coords)
    season = meta.get('season')
    scene = {'id': meta['id'],
             'name': str(meta.get('name') or meta['id']),
             'season': season if isinstance(season, int) else 0,
             'coop': bool(meta.get('coop')),
             'coords': coords,
             'stages': stages,
             'items': items}
    order = meta.get('order')
    return scene, (order if isinstance(order, int) else None)


def load_cards() -> 'list[dict]':
    '''Load every map folder of cards/; order = metadata.order (folders without it go last, by id).'''
    global CARDS_DIR
    cards_dir = find_cards_dir()
    CARDS_DIR = cards_dir
    scenes = []
    for scene_dir in sorted((p for p in cards_dir.iterdir() if p.is_dir())):
        if not ((scene_dir / 'metadata.json').is_file() and (scene_dir / 'cords' / 'coords.json').is_file()):
            raise DreamscapeError(f'cards/{scene_dir.name}: не карта (нет metadata.json или cords/coords.json) — папку нужно удалить или достроить')
        scene, order = _load_scene_folder(scene_dir)
        scenes.append((order, scene))
    scenes.sort(key=lambda pair: (pair[0] is None, pair[0] if pair[0] is not None else 0, pair[1]['id']))
    return [scene for _, scene in scenes]


MAPS = load_cards()
ALL_ITEMS = sorted({item for scene in MAPS for item in scene['items']})
SOLO_MAP_COUNT = sum((not scene['coop'] for scene in MAPS))
SOLO_MAPS = [scene for scene in MAPS if not scene['coop']]
