'''Build the unified cards/ data model — one folder per map.

STATUS: one-shot migration tool — the migration is DONE (2026-12-20, cards/
built and verified, specs/003). Kept for audit/reference only: it reads the
LEGACY multi-source layout (dreamscape_maps/ + COORD_OVERRIDES +
dreamscape-learned.json) via the pre-003 admin_data.DataLayer, which no longer
exists — it is NOT runnable against the current src/ (admin_data reads cards/
now, maps.py has no COORD_OVERRIDES). Do not "fix" it back to life; cards/ is
the single source of map data (constitution II, v2.0.0).

Layout (user-specified model):

    cards/<map_id>/
        <scene>.png [...]    scene screenshots, all variants (copied, read-only)
        cords/coords.json   THE single unified coordinate set: {item: [x, y]}
        metadata.json       everything to describe the map: name, season, coop,
                            order, images, stages, items, per-source stats,
                            conflicts (who won and why), merged aliases,
                            review flags, provenance

Sources (all read-only, never modified):
    base     dreamscape_maps/<id>/scene.json  (+ stage-NN.json for stages)
    override COORD_OVERRIDES in src/dreamscape_bot/maps.py
    learned  dreamscape-learned.json

Coordinate meaning: percents of the scene region (SCENE_RECT), same as the
runtime and the admin panel — NOT percents of the full 930x2048 screen.

Canonical keys: one per item per map (the bot's own identity rules):
    normalise_en(key) non-empty -> that key (cyrillic stripped: «буква l» -> l)
    else RU_NAMES[normalise(key)] -> an english name of the russian variant
                                     (prefer one present in base/override)
    else keep the normalised text (unmapped russian key)
    english names sharing a russian variant are NOT auto-merged (one russian
    word may be a translation of several different items: «труба» = pipe =
    trumpet); only explicit EXPLICIT_MERGES apply

Conflict resolution (one canonical key, different points):
    1. DECISIONS below — visually verified against the scene screenshots
       (2026-12-20, _work/annotated/); the note is stored in metadata.json;
    2. otherwise the bot runtime priority: learned > override > base
       (scene['coords'] is written in that order, maps.py + learn.py).
    Explicit name merges (OCR typos, same-item name variants): EXPLICIT_MERGES.

Re-run: build/.venv/Scripts/python admin/build_cards.py
The build is a full rebuild of cards/ — manual edits inside cards/ are
overwritten by the next run (edit the source data files instead).
'''

from __future__ import annotations
import json
import re
import shutil
import sys
from collections import Counter
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from admin_data import (DataLayer, SRC_BASE, SRC_OVERRIDE, SRC_LEARNED,
                        ORIGIN_CUSTOM, SCENES_DIR, ROOT)

TODAY = date.today().isoformat()

# --- verdicts from the screenshot review (2026-12-20) -----------------------
# (map_id, canonical) -> (winning raw key, winning source, note).  The note is
# copied verbatim into metadata.json so the choice stays reviewable later.
DECISIONS = {
    ('market', 'medkit'): (
        'medkit', SRC_LEARNED,
        'скрин: learned-точка (9.73, 59.81) на красной аптечке у лотка; '
        'base (83.82, 57.61) — у куста аптечки нет'),
    ('market', 'goggles'): (
        'goggles', SRC_BASE,
        'скрин: base (87.47, 84.40) на очках на снегу; '
        'learned (90.49, 74.29) — на рюкзаке'),
    ('market', 'blackboard'): (
        'blackboard', SRC_BASE,
        'скрин: learned (63.05, 67.79) на латунном колокольчике; '
        'base (51.67, 47.17) — доска на центральном столе'),
    ('outpost', 'chain'): (
        'chain', SRC_BASE,
        'скрин (outpost__2): base (52.47, 64.66) на цепи у венка; '
        'learned (57.08, 73.21) — пустой снег'),
    ('hangar-season-5', 'medkit'): (
        'аптечка', SRC_LEARNED,
        'скрин: аптечка на полке слева (~21, 42); learned-точка '
        '«first aid kit» (17.00, 82.29) — фантом (аптечки там нет), отброшена'),
}

# Explicit merges: (map_id, raw key) -> canonical english key.
# Only merges the rule-based canon_key cannot see or must not guess:
#   - OCR typos/mixes in learned keys (balloons, erate, «луna»);
#   - two english names of ONE item sharing a russian variant
#     (first aid kit / medkit, both «аптечка») — verified on the screenshot.
# Note: a mixed cyrillic/latin OCR key is canonicalised by normalise_en()
# (cyrillic stripped, bot rule I2) — such fragments (e.g. «луna» -> na) must
# be routed here or reviewed, never left as item keys.
# Different items that happen to share a russian word (pipe/trumpet,
# chimney/pipe, arrow sign/sign post, lantern/streetlight, seashell/shell,
# flower vase/vase) are deliberately NOT merged.
EXPLICIT_MERGES = {
    ('garden-season-5', 'balloons'): 'balloon',
    ('amusement-park', 'erate'): 'crate',
    ('hangar-season-5', 'first aid kit'): 'medkit',
    ('outpost', 'луna'): 'moon',  # OCR mix of «луна» (moon)
}

# items that need a human look (recorded in metadata.json «review»)
REVIEW = {
    ('hangar-season-5', 'pipe'):
        'скрин: обе точки на верхней стене у окна, трубу различить не удалось; '
        'оставлена learned (приоритет) — проверить вручную',
    ('garden-season-5', 'camera'):
        'скрин маленький и с иным соотношением сторон; обе точки у левого края; '
        'оставлена learned (приоритет) — проверить вручную',
    ('outpost', 'wind vane'):
        'скрин: обе точки на коньке крыши (флаг рядом); '
        'оставлена learned (приоритет) — проверить вручную',
    ('office', 'n'):
        'скрин: обе точки на окне; карточка с буквой видна на правом шкафу '
        '(~75, 30); оставлена learned (приоритет) — проверить вручную',
    ('amusement-park', 'crate'):
        'скрин: ящик не виден ни по одной из точек (base — тропа, '
        'learned «erate» — край скамьи); оставлена learned (приоритет) '
        '— проверить вручную',
    ('lighthouse', 'barrel'):
        'fuzzy-кандидат с «parcel» [learned] (d=2) НЕ объединён; скрина нет — '
        'проверить, один ли это предмет',
    ('lighthouse', 'parcel'):
        'fuzzy-кандидат с «barrel» [base] (d=2) НЕ объединён; скрина нет — '
        'проверить, один ли это предмет',
    ('outpost', 'moon'):
        'learned-ключ «луna» (OCR-микс «луна») объединён в moon; '
        'точки (87.83, 13.26) и base (87.15, 12.75) — одна луна',
}

SRC_NAME = {SRC_BASE: 'base_file', SRC_OVERRIDE: 'override', SRC_LEARNED: 'learned'}
PRIORITY = (SRC_LEARNED, SRC_OVERRIDE, SRC_BASE)


def canon_key(N, key: str, base_ov_keys: set[str]) -> str:
    '''Canonical (english) key for a raw item key of this map.

    Follows the bot's own identity rules (names.py):
      I2  normalise_en() non-empty -> that (cyrillic is stripped, so
          «буква l» -> l, «буква n» -> n — the same rule the duplicate
          analysis used)
      I3  otherwise RU_NAMES[normalise(key)] -> one of the english names
          of the russian variant (prefer the one present in this map's
          base/override items, else the first sorted one)
      else keep the normalised text (unmapped russian key)
    Note: one russian variant may translate several DIFFERENT items
    («труба» -> pipe AND trumpet), so english names are NEVER auto-merged
    through shared russian variants — only explicit EXPLICIT_MERGES.
    '''
    e = N.normalise_en(key)
    if e:
        return e
    nk = N.normalise(key)
    cands = N.RU_NAMES.get(nk) or set()
    if not cands:
        return nk
    pref = [v for v in sorted(cands) if v in base_ov_keys]
    return pref[0] if pref else sorted(cands)[0]


def main() -> int:
    layer = DataLayer()
    snap = layer.load_all()
    if snap.errors:
        for e in snap.errors:
            print('DATA ERROR:', e, file=sys.stderr)
        return 1
    N = layer._names_mod
    scenes_dir = ROOT / SCENES_DIR
    cards = ROOT / 'cards'
    if cards.exists():
        shutil.rmtree(cards)

    total_unified = 0
    total_conflicts = 0
    total_merged = 0
    total_review = 0

    for m in snap.maps:
        map_dir = cards / m.id
        cords_dir = map_dir / 'cords'
        cords_dir.mkdir(parents=True, exist_ok=True)

        # 1) screenshots: all variants, copied read-only
        images = sorted(
            p.name for p in scenes_dir.glob('*.png')
            if p.stem == m.id or p.stem.startswith(m.id + '__'))
        for name in images:
            shutil.copy2(scenes_dir / name, map_dir / name)

        # 2) per-source raw entries: (key, source, x, y)
        entries = [(it.key, it.source, it.x_pct, it.y_pct) for it in m.items]
        base_ov_keys = {
            N.normalise_en(k) for k, s, _, _ in entries
            if s in (SRC_BASE, SRC_OVERRIDE) and not re.search(r'[а-яё]', k)
        }

        # forced merges: raw key -> canonical english key (see EXPLICIT_MERGES)
        forced = {typo: target
                  for (mid, typo), target in EXPLICIT_MERGES.items() if mid == m.id}

        # 3) group by canonical key
        groups: dict[str, list] = {}
        alias_of: dict[str, list[str]] = {}
        for k, s, x, y in entries:
            c = forced.get(k, canon_key(N, k, base_ov_keys))
            groups.setdefault(c, []).append((k, s, x, y))
            if c != k:
                alias_of.setdefault(c, []).append(k)

        # 4) one point per canonical key
        coords: dict[str, list[float]] = {}
        conflicts, merged, review = [], [], []
        for c in sorted(groups):
            members = groups[c]
            with_pt = [t for t in members if t[2] is not None and t[3] is not None]
            if not with_pt:
                continue
            note, how = None, 'single'
            if (m.id, c) in DECISIONS:
                win_key, win_src, note = DECISIONS[(m.id, c)]
                chosen = next(t for t in with_pt
                              if t[0] == win_key and t[1] == win_src)
                how = 'decision'
            else:
                chosen = None
                for src in PRIORITY:
                    cands = sorted(t for t in with_pt if t[1] == src)
                    if cands:
                        chosen = cands[0]
                        how = 'priority'
                        break
            k, s, x, y = chosen
            coords[c] = [round(x, 4), round(y, 4)]
            pts = {(round(t[2], 4), round(t[3], 4)) for t in with_pt}
            if len(pts) > 1:
                conflicts.append({
                    'item': c,
                    'chosen': {'key': k, 'source': SRC_NAME[s], 'x': round(x, 4), 'y': round(y, 4)},
                    'rejected': [
                        {'key': t[0], 'source': SRC_NAME[t[1]], 'x': round(t[2], 4), 'y': round(t[3], 4)}
                        for t in with_pt if not (t[2] == x and t[3] == y)],
                    'resolution': how,
                    'note': note or ('по приоритету learned > override > base'
                                     if how == 'priority' else ''),
                })
            for (mk, ms, mx, my) in members:
                if mk != c:
                    merged.append({'key': mk, 'source': SRC_NAME[ms],
                                   'x': round(mx, 4) if mx is not None else None,
                                   'y': round(my, 4) if my is not None else None})
            if (m.id, c) in REVIEW:
                review.append({'item': c, 'note': REVIEW[(m.id, c)]})

        # 5) stages (base maps only)
        stages = []
        if m.origin != ORIGIN_CUSTOM:
            sdir = ROOT / 'dreamscape_maps' / m.id
            for sp in sorted(sdir.glob('stage-*.json')):
                try:
                    stages.append({'file': sp.name,
                                   'items': json.loads(sp.read_text(encoding='utf-8'))['items']})
                except Exception as exc:
                    review.append({'item': sp.name, 'note': f'stage file unreadable: {exc}'})

        # 6) coords.json — the single unified set
        (cords_dir / 'coords.json').write_text(
            json.dumps(coords, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')

        # 7) metadata.json
        n_by_src = Counter(s for _, s, _, _ in entries)
        meta = {
            'id': m.id,
            'name': m.name,
            'season': m.season,
            'coop': m.coop,
            'origin': m.origin,
            'order': m.order,
            'images': images,
            'stages': stages,
            'items': sorted(groups),
            'items_without_coords': sorted(c for c, g in groups.items()
                                           if not any(t[2] is not None for t in g)),
            'stats': {
                'base_file': n_by_src.get(SRC_BASE, 0),
                'override': n_by_src.get(SRC_OVERRIDE, 0),
                'learned': n_by_src.get(SRC_LEARNED, 0),
                'unified': len(coords),
                'conflicts': len(conflicts),
                'merged_aliases': len(merged),
            },
            'conflicts': conflicts,
            'merged_aliases': [
                {'canonical': c,
                 'aliases': [a for a in merged if a['key'] in alias_of[c]]}
                for c in sorted(alias_of)
            ],
            'review': review,
            'generated': {
                'date': TODAY,
                'tool': 'admin/build_cards.py',
                'coordinate_system': 'percents of the scene region (SCENE_RECT)',
                'priority': 'learned > override > base (runtime), overridden by DECISIONS',
                'sources': {
                    'base_file': f'dreamscape_maps/{m.id}/scene.json' if m.origin != ORIGIN_CUSTOM else None,
                    'override': 'src/dreamscape_bot/maps.py COORD_OVERRIDES',
                    'learned': 'dreamscape-learned.json',
                },
            },
        }
        (map_dir / 'metadata.json').write_text(
            json.dumps(meta, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')

        total_unified += len(coords)
        total_conflicts += len(conflicts)
        total_merged += len(merged)
        total_review += len(review)

    print(f'maps: {len(snap.maps)}  folders: {len(list(cards.iterdir()))}')
    print(f'unified items: {total_unified}  conflicts: {total_conflicts}  '
          f'merged aliases: {total_merged}  review: {total_review}')
    print('out: ' + str(cards))
    return 0


if __name__ == '__main__':
    sys.exit(main())
