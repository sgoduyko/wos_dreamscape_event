'''File-based map data: dreamscape_maps/<scene_id>/scene.json + stage-NN.json.'''

from __future__ import annotations
import json
import sys
from pathlib import Path

COORD_OVERRIDES = {'garden-season-5': {'camera': (5.59, 90.03)}, 'hangar-season-5': {'pipe': (87.37, 7.49), 'road cone': (8.6, 91.84), 'plant': (92.89, 4.36)}, 'kitchen-season-5': {'pipe': (9.19, 10.44)}, 'city-hall-season-5': {'motorcycle': (9.0, 56.27), 'tower': (6.45, 17.29)}, 'hospital-season-5': {'cane': (5.56, 73.84)}, 'court-season-5': {'binoculars': (7.37, 92.43), 'coat': (6.46, 56.45), 'wheat': (41.34, 5.82)}, 'reading-room': {'globe': (6.98, 24.2), 'ball': (7.44, 80.2)}, 'amusement-park': {'bubbles': (8.37, 39.91), 'teddy': (5.35, 74.86)}, 'repair-shop': {'pipe': (4.25, 38.06)}, 'ferris-wheel': {'crate': (11.66, 92.23)}, 'aquarium': {'penguin': (61.04, 91.9)}, 'museum': {'gold coins': (7.76, 87.66), 'vent': (9.85, 5.89), 'rope railing': (67.91, 58.75), 'crescent moon': (78.11, 15.92)}, 'courtyard': {'notebook': (5.72, 68.65), 'pot': (77.25, 57.94), 'fruit basket': (42.97, 61.76), 'steak': (21.08, 67.6)}, 'garage': {'lounge chair': (9.88, 62.78)}, 'ship-deck': {'mug': (89.62, 75.89)}, 'attic': {'mug': (65.87, 82.93), 'socks': (34.08, 87.46), 'curtain': (3.92, 36.99)}, 'ballroom': {'picture frame': (6.89, 21.68), 'snake': (12.17, 41.61)}, 'market': {'newspaper': (12.42, 88.6), 'telescope': (9.57, 51.74)}, 'inn-season-5': {'target': (2.88, 51.33)}, 'cafes': {'clock': (92.18, 9.46), 'flag garland': (7.82, 14.83), 'ladder': (3.55, 37.89), 'star': (5.77, 3.4)}, 'luminari-citadel-day-2': {'carpet roll': (9.19, 68.66)}, 'tree-of-life': {'bench': (6.52, 57.34)}}

def find_maps_dir():
    '''Locate the dreamscape_maps directory; None if it is missing.'''
    candidates = [Path.cwd() / 'dreamscape_maps']
    if getattr(sys, 'frozen', False):
        # PyInstaller onedir: данные лежат в _internal/ (= sys._MEIPASS).
        meipass = getattr(sys, '_MEIPASS', None)
        if meipass:
            candidates.append(Path(meipass) / 'dreamscape_maps')
        candidates.append(Path(sys.executable).resolve().parent / 'dreamscape_maps')
    here = Path(__file__).resolve()
    candidates += [here.parents[2] / 'dreamscape_maps',
                   here.parents[1] / 'dreamscape_maps',
                   here.parents[0] / 'dreamscape_maps']
    for candidate in candidates:
        if (candidate / 'index.json').is_file():
            return candidate
    print('dreamscape_maps/index.json not found; starting without built-in maps. Looked in:', file=sys.stderr)
    for candidate in candidates:
        print('  - ' + str(candidate), file=sys.stderr)
    return None


def load_maps() -> 'list[dict]':
    '''Load every scene in index.json order; one folder per scene.'''
    maps_dir = find_maps_dir()
    if maps_dir is None:
        return []
    maps = []
    for scene_id in json.loads((maps_dir / 'index.json').read_text(encoding='utf-8')):
        scene_dir = maps_dir / scene_id
        payload = json.loads((scene_dir / 'scene.json').read_text(encoding='utf-8'))
        coords = {key: tuple(value) for key, value in payload.get('coords', {}).items()}
        stages = [set(json.loads(path.read_text(encoding='utf-8'))['items']) for path in sorted(scene_dir.glob('stage-*.json'))]
        maps.append({'id': payload['id'], 'name': payload['name'], 'season': payload['season'], 'coop': payload['coop'], 'coords': coords, 'stages': stages, 'items': set(payload.get('items', []))})
    for scene in maps:
        overrides = COORD_OVERRIDES.get(scene['id'], {})
        scene['coords'].update(overrides)
        scene['items'].update(overrides)
    return maps


MAPS = load_maps()
ALL_ITEMS = sorted({item for scene in MAPS for item in scene['items']})
SOLO_MAP_COUNT = sum((not scene['coop'] for scene in MAPS))
SOLO_MAPS = [scene for scene in MAPS if not scene['coop']]
