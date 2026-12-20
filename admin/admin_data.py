'''Read-only data layer for the Dreamscape map admin panel.

Loads all map data from the repository files and reuses the bot's own
self-contained data modules (src/dreamscape_bot/maps.py, names.py) via
direct file import — without importing the heavy dreamscape_bot package
(research.md R1).  Nothing here ever writes to the data files (FR-012).

Item sources (data-model.md Item.source, research.md R6):
  base_file — item/coord from dreamscape_maps/<id>/scene.json
  override  — item present in COORD_OVERRIDES[map_id] and absent from the
              file's coords (42/42 verified: the overrides only fill gaps)
  learned   — raw OCR key from dreamscape-learned.json
'''

from __future__ import annotations
import importlib.util
import json
import sys
from dataclasses import dataclass, field
from pathlib import Path

REF_W, REF_H = 540, 960  # reference screen of the game, percents are relative to it

ROOT = Path(__file__).resolve().parent.parent
SCENES_DIR = 'dreamscape_scenes'
LEARNED_FILENAME = 'dreamscape-learned.json'
CUSTOM_MAPS_FILENAME = 'dreamscape_custom_maps.json'
RU_NAMES_FILENAME = 'dreamscape_ru_names.txt'
MAPS_REL = Path('src') / 'dreamscape_bot' / 'maps.py'
NAMES_REL = Path('src') / 'dreamscape_bot' / 'names.py'

SRC_BASE = 'base_file'
SRC_OVERRIDE = 'override'
SRC_LEARNED = 'learned'
ORIGIN_BASE = 'base'
ORIGIN_CUSTOM = 'custom'


@dataclass
class ItemInfo:
    '''One known item of a map (data-model.md Item).

    Identity: (map_id, source, key) — the same item may exist in several
    sources as separate entries (data-model.md Item).
    '''
    key: str                     # raw name/key, exactly as in the data (principle III)
    source: str                  # base_file | override | learned
    x_pct: float | None = None   # percent of 540x960 (0..100); None = no coord
    y_pct: float | None = None
    label_ru: str = ''           # first EN_TO_RU variant; raw key when not in dict
    label_en: str = ''           # original name/key


@dataclass
class MapInfo:
    '''A map row of the admin list (data-model.md Map).'''
    id: str
    name: str
    season: int | None
    coop: bool | None
    origin: str                  # base | custom
    order: int                   # list position (base: index.json order, then custom)
    items: list[ItemInfo] = field(default_factory=list)
    scene_png: Path | None = None


@dataclass
class DataSnapshot:
    '''One full read of the data files; reusable for «Refresh» (FR-016).'''
    maps: list[MapInfo]
    errors: list[str]
    ru_dictionary_size: int
    scene_count: int


def _load_module(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


class DataLayer:
    '''Reads the repository data files into DataSnapshot objects.'''

    def __init__(self, root: Path = ROOT):
        self.root = Path(root)
        self._maps_mod = None
        self._names_mod = None

    def _modules(self, errors: list[str]):
        '''Bot data modules (R1); a missing/broken module is an error, not a crash (FR-014).

        Re-attempted on every load() so a «Refresh» picks up files that appeared meanwhile.
        '''
        if self._maps_mod is None:
            try:
                self._maps_mod = _load_module('_admin_maps', self.root / MAPS_REL)
            except Exception as exc:
                errors.append(f'src/dreamscape_bot/maps.py: {exc}')
        if self._names_mod is None:
            try:
                self._names_mod = _load_module('_admin_names', self.root / NAMES_REL)
            except Exception as exc:
                errors.append(f'src/dreamscape_bot/names.py: {exc}')
        return self._maps_mod, self._names_mod

    def scene_png_path(self, map_id: str) -> Path | None:
        '''Base screenshot variant only (spec Assumptions); None if absent.'''
        path = self.root / SCENES_DIR / f'{map_id}.png'
        return path if path.is_file() else None

    def _ru_name(self, key: str) -> str:
        '''Russian label (data-model.md Item.label_ru): first EN_TO_RU
        variant; the raw key when already-Cyrillic or absent from the dict.'''
        if self._names_mod is not None:
            return self._names_mod.EN_TO_RU.get(self._names_mod.normalise_en(key), key)
        return key

    def _make_item(self, key: str, source: str, x: float | None, y: float | None) -> ItemInfo:
        return ItemInfo(key=key, source=source, x_pct=x, y_pct=y,
                        label_ru=self._ru_name(key), label_en=key)

    def _load_learned(self, errors: list[str]) -> dict[str, dict[str, tuple[float, float]]]:
        learned: dict[str, dict[str, tuple[float, float]]] = {}
        path = self.root / LEARNED_FILENAME
        if not path.is_file():
            errors.append(f'{LEARNED_FILENAME}: файл не найден')
            return learned
        try:
            payload = json.loads(path.read_text(encoding='utf-8'))
            for map_id, entries in (payload.get('maps') or {}).items():
                learned[str(map_id)] = {str(k): (float(v[0]), float(v[1])) for k, v in entries.items()}
        except Exception as exc:
            errors.append(f'{LEARNED_FILENAME}: {exc}')
        return learned

    def _load_customs(self, errors: list[str]) -> list[tuple[str, str]]:
        customs: list[tuple[str, str]] = []
        path = self.root / CUSTOM_MAPS_FILENAME
        if not path.is_file():
            errors.append(f'{CUSTOM_MAPS_FILENAME}: файл не найден')
            return customs
        try:
            for entry in json.loads(path.read_text(encoding='utf-8')):
                cid = str(entry['id'])
                customs.append((cid, str(entry.get('name') or cid)))
        except Exception as exc:
            errors.append(f'{CUSTOM_MAPS_FILENAME}: {exc}')
        return customs

    def _load_base_map(self, maps_dir: Path, scene_id: str, order: int,
                       overrides: dict, learned_map: dict[str, tuple[float, float]],
                       errors: list[str]) -> MapInfo | None:
        path = maps_dir / scene_id / 'scene.json'
        try:
            payload = json.loads(path.read_text(encoding='utf-8'))
            raw_coords = {str(k): (float(v[0]), float(v[1])) for k, v in (payload.get('coords') or {}).items()}
            raw_items = set(str(i) for i in (payload.get('items') or []))
        except Exception as exc:
            errors.append(f'dreamscape_maps/{scene_id}/scene.json: {exc}')
            return None
        ov = overrides.get(payload.get('id', scene_id), {})
        m = MapInfo(id=str(payload.get('id', scene_id)), name=str(payload.get('name') or scene_id),
                    season=payload.get('season'), coop=payload.get('coop'),
                    origin=ORIGIN_BASE, order=order)
        # base_file items: everything the file knows (items list union coords keys)
        for name in sorted(raw_items | raw_coords.keys()):
            in_file, in_ov = name in raw_coords, name in ov
            if in_ov and not in_file:
                m.items.append(self._make_item(name, SRC_OVERRIDE, ov[name][0], ov[name][1]))
            elif in_file:
                x, y = ov[name] if in_ov else raw_coords[name]  # merged effective value, as in load_maps()
                m.items.append(self._make_item(name, SRC_BASE, x, y))
            else:
                m.items.append(self._make_item(name, SRC_BASE, None, None))  # no coordinates yet
        # override-only items (absent from the file entirely)
        for name in sorted(ov):
            if name not in raw_items and name not in raw_coords:
                m.items.append(self._make_item(name, SRC_OVERRIDE, ov[name][0], ov[name][1]))
        self._attach_learned(m, learned_map)
        m.scene_png = self.scene_png_path(m.id)
        return m

    def _attach_learned(self, m: MapInfo, learned_map: dict[str, tuple[float, float]]) -> None:
        for key in sorted(learned_map):
            x, y = learned_map[key]
            m.items.append(self._make_item(key, SRC_LEARNED, x, y))

    def load_all(self) -> DataSnapshot:
        '''Read all data files (read-only) and return a fresh snapshot (T002).'''
        errors: list[str] = []
        maps_mod, names_mod = self._modules(errors)

        # RU name dictionary (first variant per EN_TO_RU, research.md R5)
        if names_mod is not None:
            try:
                names_mod.EN_TO_RU.clear()
                names_mod.load_ru_names(self.root / RU_NAMES_FILENAME)
            except Exception as exc:
                errors.append(f'{RU_NAMES_FILENAME}: {exc}')

        # Scene PNGs
        scenes_dir = self.root / SCENES_DIR
        if scenes_dir.is_dir():
            scene_count = len(list(scenes_dir.glob('*.png')))
        else:
            scene_count = 0
            errors.append(f'{SCENES_DIR}/: папка не найдена')

        learned = self._load_learned(errors)
        customs = self._load_customs(errors)

        # Base maps in index.json order
        maps: list[MapInfo] = []
        known_ids: set[str] = set()
        # The data root is authoritative (the admin panel always runs from the repository).
        root_maps = self.root / 'dreamscape_maps'
        maps_dir = root_maps if (root_maps / 'index.json').is_file() else None
        if maps_dir is None:
            errors.append('dreamscape_maps/index.json: не найден (база карт недоступна)')
        else:
            index: list[str] = []
            try:
                index = json.loads((maps_dir / 'index.json').read_text(encoding='utf-8'))
            except Exception as exc:
                errors.append(f'dreamscape_maps/index.json: {exc}')
            overrides = maps_mod.COORD_OVERRIDES if maps_mod is not None else {}
            for order, scene_id in enumerate(index):
                m = self._load_base_map(maps_dir, scene_id, order, overrides,
                                        learned.get(str(scene_id), {}), errors)
                if m is not None:
                    maps.append(m)
                    known_ids.add(m.id)

        # Custom maps (after the base ones)
        for cid, cname in customs:
            m = MapInfo(id=cid, name=cname, season=None, coop=None,
                        origin=ORIGIN_CUSTOM, order=len(maps))
            self._attach_learned(m, learned.get(cid, {}))
            m.scene_png = self.scene_png_path(cid)
            maps.append(m)
            known_ids.add(cid)

        # Learned data for an id known to neither base nor custom maps
        for map_id in learned:
            if map_id not in known_ids:
                m = MapInfo(id=map_id, name=map_id, season=None, coop=None,
                            origin=ORIGIN_CUSTOM, order=len(maps))
                self._attach_learned(m, learned[map_id])
                m.scene_png = self.scene_png_path(map_id)
                maps.append(m)
                known_ids.add(map_id)

        return DataSnapshot(maps=maps, errors=errors,
                            ru_dictionary_size=len(names_mod.EN_TO_RU) if names_mod is not None else 0,
                            scene_count=scene_count)
