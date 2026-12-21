'''Read-only data layer for the Dreamscape map admin panel.

Loads all map data from the repository's cards/ directory — the bot's single
source of map data (constitution II, v2.0.0): cards/<id>/metadata.json +
cords/coords.json + scene pictures. The bot's self-contained names module
(src/dreamscape_bot/names.py) is reused via direct file import — without
importing the heavy dreamscape_bot package (research.md R1). Nothing here
ever writes to the data files (FR-012).
'''

from __future__ import annotations
import importlib.util
import json
import sys
from dataclasses import dataclass, field
from pathlib import Path

REF_W, REF_H = 540, 960  # reference screen of the game, percents are relative to it

ROOT = Path(__file__).resolve().parent.parent
CARDS_DIRNAME = 'cards'
RU_NAMES_FILENAME = 'dreamscape_ru_names.txt'
NAMES_REL = Path('src') / 'dreamscape_bot' / 'names.py'
IMAGE_SUFFIXES = ('.png', '.jpg', '.jpeg', '.webp', '.bmp')
ORIGIN_BASE = 'base'
ORIGIN_CUSTOM = 'custom'


@dataclass
class ItemInfo:
    '''One known item of a map (data-model.md Item).

    Identity: (map_id, key) — one unified set per map (cards/).
    '''
    key: str                     # raw name/key, exactly as in the data (principle III)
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
    origin: str                  # base | custom (metadata.origin)
    order: int                   # metadata.order (the bot's list position)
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
    '''Reads the cards/ data into DataSnapshot objects (single source).'''

    def __init__(self, root: Path = ROOT):
        self.root = Path(root)
        self._names_mod = None

    def _names(self, errors: list[str]):
        '''Bot name dictionary module (R1); a missing/broken module is an error, not a crash (FR-014).

        Re-attempted on every load() so a «Refresh» picks up files that appeared meanwhile.
        '''
        if self._names_mod is None:
            try:
                self._names_mod = _load_module('_admin_names', self.root / NAMES_REL)
            except Exception as exc:
                errors.append(f'src/dreamscape_bot/names.py: {exc}')
        return self._names_mod

    @staticmethod
    def scene_images(scene_dir: Path) -> list[Path]:
        '''Scene pictures of a map card: cards/<id>/*.png (and other image suffixes).'''
        return sorted(p for p in scene_dir.iterdir() if p.suffix.lower() in IMAGE_SUFFIXES)

    def scene_png_path(self, scene_dir: Path) -> Path | None:
        '''Base screenshot variant only (spec Assumptions); None if absent.'''
        base = scene_dir / (scene_dir.name + '.png')
        if base.is_file():
            return base
        images = self.scene_images(scene_dir)
        return images[0] if images else None

    def _ru_name(self, key: str) -> str:
        '''Russian label (data-model.md Item.label_ru): first EN_TO_RU
        variant; the raw key when already-Cyrillic or absent from the dict.'''
        if self._names_mod is not None:
            return self._names_mod.EN_TO_RU.get(self._names_mod.normalise_en(key), key)
        return key

    def _make_item(self, key: str, x: float | None, y: float | None) -> ItemInfo:
        return ItemInfo(key=key, x_pct=x, y_pct=y,
                        label_ru=self._ru_name(key), label_en=key)

    def _load_card(self, scene_dir: Path, errors: list[str]) -> MapInfo | None:
        '''One map card: metadata.json + cords/coords.json (the bot's shape).'''
        try:
            meta = json.loads((scene_dir / 'metadata.json').read_text(encoding='utf-8-sig'))
        except Exception as exc:
            errors.append(f'cards/{scene_dir.name}/metadata.json: {exc}')
            return None
        if not isinstance(meta, dict) or not isinstance(meta.get('id'), str) or not meta['id']:
            errors.append(f'cards/{scene_dir.name}/metadata.json: отсутствует поле "id"')
            return None
        try:
            coords_raw = json.loads((scene_dir / 'cords' / 'coords.json').read_text(encoding='utf-8-sig'))
        except Exception as exc:
            errors.append(f'cards/{scene_dir.name}/cords/coords.json: {exc}')
            return None
        if not isinstance(coords_raw, dict):
            errors.append(f'cards/{scene_dir.name}/cords/coords.json: ожидался объект {{предмет: [x, y]}}')
            return None
        m = MapInfo(id=meta['id'],
                    name=str(meta.get('name') or meta['id']),
                    season=meta.get('season'),
                    coop=meta.get('coop'),
                    origin=str(meta.get('origin') or ORIGIN_CUSTOM),
                    order=meta.get('order') if isinstance(meta.get('order'), int) else 10**9)
        raw_items = {str(i) for i in (meta.get('items') or []) if isinstance(i, str)}
        seen: set[str] = set()
        for key in sorted(coords_raw):
            value = coords_raw[key]
            if not isinstance(value, (list, tuple)) or len(value) != 2:
                errors.append(f'cards/{scene_dir.name}/cords/coords.json: "{key}" — координата не [x, y]')
                continue
            try:
                x, y = float(value[0]), float(value[1])
            except (TypeError, ValueError):
                errors.append(f'cards/{scene_dir.name}/cords/coords.json: "{key}" — координата не числа')
                continue
            m.items.append(self._make_item(str(key), x, y))
            seen.add(str(key))
        for key in sorted(raw_items - seen):
            m.items.append(self._make_item(key, None, None))  # no coordinates yet
        m.scene_png = self.scene_png_path(scene_dir)
        return m

    def load_all(self) -> DataSnapshot:
        '''Read cards/ (read-only) and return a fresh snapshot (T002).'''
        errors: list[str] = []
        names_mod = self._names(errors)

        # RU name dictionary (first variant per EN_TO_RU, research.md R5)
        if names_mod is not None:
            try:
                names_mod.EN_TO_RU.clear()
                names_mod.load_ru_names(self.root / RU_NAMES_FILENAME)
            except Exception as exc:
                errors.append(f'{RU_NAMES_FILENAME}: {exc}')

        maps: list[MapInfo] = []
        scene_count = 0
        cards_dir = self.root / CARDS_DIRNAME
        if not cards_dir.is_dir():
            errors.append(f'{CARDS_DIRNAME}/: папка не найдена')
        else:
            for scene_dir in sorted(p for p in cards_dir.iterdir() if p.is_dir()):
                if not ((scene_dir / 'metadata.json').is_file() and (scene_dir / 'cords' / 'coords.json').is_file()):
                    errors.append(f'cards/{scene_dir.name}: не карта (нет metadata.json или cords/coords.json)')
                    continue
                m = self._load_card(scene_dir, errors)
                if m is not None:
                    maps.append(m)
                scene_count += len(self.scene_images(scene_dir))
        # the bot's order: metadata.order, folders without it last (by id)
        maps.sort(key=lambda m: (m.order == 10**9, m.order, m.id))

        return DataSnapshot(maps=maps, errors=errors,
                            ru_dictionary_size=len(names_mod.EN_TO_RU) if names_mod is not None else 0,
                            scene_count=scene_count)
