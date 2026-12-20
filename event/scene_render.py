'''Синтетическая сцена Dreamscape для dev-стенда (event/).

Рендерит PNG 720x1280, который бот получает как ADB-скриншот.
Геометрия — reference-полотно 930x2048, масштаб 0.625, сдвиг X = 69.375
(R7, research.md). Все данные репозитория читаются только (FR-005):
карты из dreamscape_maps/, фоны-кропы из dreamscape_scenes/,
координаты из dreamscape-learned.json, переопределения — из maps.py (AST).
'''

from __future__ import annotations

import ast
import io
import json
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

# --- reference-геометрия (src/dreamscape_bot/constants.py, чтение) ---
REF_W, REF_H = 930, 2048
SCENE_RECT = (21, 224, 909, 1676)
TARGET_TEXT_RECT = (20, 1770, 910, 1885)
COOP_TARGET_TEXT_RECT = (20, 1665, 910, 1885)
STAGE_TEXT_RECT = (0, 55, 520, 210)
ACTIVE_BUTTON_RED_LIMIT = 115  # сверка цветов слотов, см. _draw_target_bar

# --- геометрия скриншота стенда (R7) ---
SCREEN_W, SCREEN_H = 720, 1280
SCALE = 0.625
X_SHIFT = (SCREEN_W - REF_W * SCALE) / 2  # 69.375

# Фразы по языкам сцены (FR-010): бот понимает и те, и другие
# (src/dreamscape_bot/targets.py stage_completion_visible; read_stage_number
# парсит «N-M» без привязки к слову «Stage/Стадия»).
COMPLETION_PHRASES = {'ru': 'Все предметы найдены!', 'en': 'All items found!'}
STAGE_WORDS = {'ru': 'Стадия', 'en': 'Stage'}
SPRITE_SIZE = 56  # ~90 reference-px * 0.625

# normalise: дословно src/dreamscape_bot/names.py (чтение, FR-005)
import re  # noqa: E402

def normalise(value: 'str') -> 'str':
    value = value.casefold().replace('\u2019', "'").replace('\u0451', 'е')
    value = re.sub("[^a-z0-9а-я' ]+", ' ', value)
    return re.sub(r'\s+', ' ', value).strip()

def ref_to_screen(x: 'float', y: 'float') -> 'tuple[float, float]':
    return X_SHIFT + x * SCALE, y * SCALE

def screen_to_ref(x: 'float', y: 'float') -> 'tuple[float, float]':
    return (x - X_SHIFT) / SCALE, y / SCALE

def scene_frame() -> 'tuple[int, int, int, int]':
    '''Белая рамка сцены в целых пикселях скриншота: (82, 140, 638, 1048).'''

    left, top = ref_to_screen(SCENE_RECT[0], SCENE_RECT[1])
    right, bottom = ref_to_screen(SCENE_RECT[2], SCENE_RECT[3])
    return int(round(left)), int(round(top)), int(round(right)), int(round(bottom))

def ref_rect_to_screen(rect: 'tuple[float, float, float, float]') -> 'tuple[float, float, float, float]':
    left, top = ref_to_screen(rect[0], rect[1])
    right, bottom = ref_to_screen(rect[2], rect[3])
    return left, top, right, bottom

def item_screen_center(x_pct: 'float', y_pct: 'float') -> 'tuple[float, float]':
    '''Центр предмета в пикселях скриншота из процентов SCENE_RECT.'''

    ref_x = SCENE_RECT[0] + x_pct / 100.0 * (SCENE_RECT[2] - SCENE_RECT[0])
    ref_y = SCENE_RECT[1] + y_pct / 100.0 * (SCENE_RECT[3] - SCENE_RECT[1])
    return ref_to_screen(ref_x, ref_y)

def item_hit_rect(x_pct: 'float', y_pct: 'float', margin: 'float' = 1.1) -> 'tuple[float, float, float, float]':
    '''Hit-box предмета (R9): отрисованный спрайт + 10% припуска с каждой стороны.'''

    cx, cy = item_screen_center(x_pct, y_pct)
    half = (SPRITE_SIZE / 2.0) * margin
    return cx - half, cy - half, cx + half, cy + half

# --- данные карт (аналог src/dreamscape_bot/maps.py + learn.py, только чтение) ---

def load_coord_overrides(maps_py: 'Path') -> 'dict[str, dict[str, tuple[float, float]]]':
    '''COORD_OVERRIDES из src/dreamscape_bot/maps.py через AST (без импорта бота).'''

    try:
        tree = ast.parse(maps_py.read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return {}
    for node in tree.body:
        if isinstance(node, ast.Assign) and any(
            getattr(target, 'id', None) == 'COORD_OVERRIDES' for target in node.targets
        ):
            try:
                return {str(k): {str(i): (float(v[0]), float(v[1])) for i, v in val.items()}
                        for k, val in ast.literal_eval(node.value).items()}
            except (ValueError, TypeError, AttributeError):
                return {}
    return {}

class SceneData:
    '''Одна карта как запись MAPS бота (id, name, season, coop, items, stages, coords).'''

    def __init__(self, payload: 'dict', stages: 'list[set]', learned_map: 'dict', overrides: 'dict'):
        self.id = payload['id']
        self.name = payload['name']
        self.season = payload['season']
        self.coop = bool(payload['coop'])
        self.items = set(payload.get('items', []))
        self.coords = {key: (float(value[0]), float(value[1]))
                       for key, value in (payload.get('coords') or {}).items()}
        self.stages = stages
        extra = overrides.get(self.id, {})
        self.coords.update(extra)
        self.items.update(extra)
        # как load_learned_coordinates: ключи normalise, значение переопределяет
        for key, value in learned_map.items():
            normalized = normalise(str(key))
            if normalized:
                self.coords[normalized] = value

    def position(self, item: 'str') -> 'tuple[float, float] | None':
        for key in (item, normalise(item)):
            if key in self.coords:
                return self.coords[key]
        return None

def load_maps(maps_dir: 'Path', learned: 'dict', overrides: 'dict') -> 'list[SceneData]':
    '''Все карты в порядке index.json (порядок = нумерация бота, не менять).'''

    maps = []
    for scene_id in json.loads((maps_dir / 'index.json').read_text(encoding='utf-8')):
        scene_dir = maps_dir / scene_id
        payload = json.loads((scene_dir / 'scene.json').read_text(encoding='utf-8'))
        stages = [set(json.loads(path.read_text(encoding='utf-8'))['items'])
                  for path in sorted(scene_dir.glob('stage-*.json'))]
        maps.append(SceneData(payload, stages, learned.get(scene_id, {}), overrides))
    return maps

def load_learned(path: 'Path') -> 'dict[str, dict[str, tuple[float, float]]]':
    '''dreamscape-learned.json (только чтение): {map_id: {имя: (xPct, yPct)}}.'''

    if not path.is_file():
        return {}
    try:
        payload = json.loads(path.read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return {}
    learned: 'dict[str, dict[str, tuple[float, float]]]' = {}
    for map_id, item_coords in (payload.get('maps') or {}).items():
        if not isinstance(item_coords, dict):
            continue
        entry = {}
        for name, value in item_coords.items():
            if isinstance(value, (list, tuple)) and len(value) == 2:
                try:
                    px, py = float(value[0]), float(value[1])
                except (TypeError, ValueError):
                    continue
                if 0.0 <= px <= 100.0 and 0.0 <= py <= 100.0:
                    entry[str(name)] = (px, py)
        if entry:
            learned[str(map_id)] = entry
    return learned

def load_ru_names(path: 'Path') -> 'dict[str, str]':
    '''dreamscape_ru_names.txt (только чтение, FR-005):
    {normalise(англ. имя): первый русский вариант}.

    Тот же формат, что читает бот (src/dreamscape_bot/names.py); бот матчит
    русские метки сцены через RU_NAMES в build_name_index, поэтому нарисованная
    метка должна совпадать с вариантом из файла 1:1 (тот же normalise).
    Нет файла → пустой словарь (все метки — английские имена карт).
    '''

    mapping: 'dict[str, str]' = {}
    if not path.is_file():
        return mapping
    for line in path.read_text(encoding='utf-8-sig').splitlines():
        line = line.strip()
        if not line or line.startswith('#') or '=' not in line:
            continue
        english, variants = line.split('=', 1)
        key = normalise(english)
        first = variants.split(';')[0].strip()
        if key and first:
            mapping.setdefault(key, first)
    return mapping

def find_background(scenes_dir: 'Path', map_id: 'str') -> 'Path | None':
    '''Захваченная сцена-фон: <map_id>.png, <map_id>__2.png, ... (первый найденный).'''

    if not scenes_dir.is_dir():
        return None
    for path in sorted(scenes_dir.iterdir()):
        if path.suffix.lower() != '.png':
            continue
        if path.stem == map_id or path.stem.startswith(map_id + '__'):
            return path
    return None

def grid_position(index: 'int') -> 'tuple[float, float]':
    '''Детерминированная сеточная расстановка предмета без координаты (R9/R11).'''

    col = index % 3
    row = index // 3
    return 20.0 + col * 30.0, 12.0 + row * 14.0

# --- шрифты и текстовые помощники ---

def _font(size: 'int', bold: 'bool' = True) -> 'ImageFont.ImageFont':
    names = ('arialbd.ttf', 'arial.ttf') if bold else ('arial.ttf', 'arialbd.ttf')
    for name in names:
        try:
            return ImageFont.truetype(name, size)
        except OSError:
            pass
    try:
        return ImageFont.truetype('C:/Windows/Fonts/arial.ttf', size)
    except OSError:
        return ImageFont.load_default(size)

def _fit_font(draw: 'ImageDraw.ImageDraw', text: 'str', max_width: 'float', max_size: 'int', bold: 'bool' = True) -> 'ImageFont.ImageFont':
    size = max_size
    while size > 8:
        font = _font(size, bold)
        left, top, right, bottom = draw.textbbox((0, 0), text, font=font)
        if right - left <= max_width and bottom - top <= max_size:
            return font
        size -= 1
    return _font(8, bold)

def _centered_text(draw: 'ImageDraw.ImageDraw', text: 'str', box: 'tuple[float, float, float, float]', fill, max_size: 'int'):
    left, top, right, bottom = box
    font = _fit_font(draw, text, (right - left) * 0.92, max_size)
    left_t, top_t, right_t, bottom_t = draw.textbbox((0, 0), text, font=font)
    x = left + ((right - left) - (right_t - left_t)) / 2.0 - left_t
    y = top + ((bottom - top) - (bottom_t - top_t)) / 2.0 - top_t
    draw.text((x, y), text, font=font, fill=fill)

def _bar_text(name: 'str') -> 'str':
    '''Регистр метки панели: короткие имена (<= 2 знака) — ВЕРХНИЙ регистр,
    остальные — как в данных карты (как в игре; строчная «o» в «h2o» не
    путается OCR с «0», и строка совпадает с выученным ключом 1:1).

    Исключение — BAR_LABEL_HINTS: имена, которые OCR в разреженном окне
    (1 активный слот из 3) стабильно читает неверно, рисуем как подсказка
    (проверено build/_t015_case_test.py; бот матчит через normalise,
    регистр не важен).'''

    text = str(name).strip()
    hint = BAR_LABEL_HINTS.get(text.lower())
    if hint is not None:
        return hint
    if BAR_UPPER_SHORT and len(text) <= 2:
        return text.upper()
    return text

def _bar_label(draw: 'ImageDraw.ImageDraw', text: 'str', box: 'tuple[float, float, float, float]', fill, max_size: 'int', word_gap: 'int' = 3):
    '''Метка слота панели целей (T015): межсловный зазор, регистр — _bar_text.

    OCR бота (ESLAV/PPOCRV5, fast-path) не читает строчные одиночные буквы
    (воспроизведение — build/_t015_repro.py), поэтому короткие имена —
    в верхнем регистре. Двусловные имена с узким зазором детект склеивает
    («COATRACK»), а матчер бота после промаха по индексу кириллизирует
    прочитанное (ocr.py match_targets), из-за чего подобие к латинскому
    имени падает и строка отклоняется — зазор должен быть достаточен,
    чтобы OCR читал слова раздельно.
    '''

    left, top, right, bottom = box
    words = text.split(' ')
    # Одиночная буква: крупнее (20 px детект читает «Z» как цифру «2», а
    # в разреженных окнах (1-2 активных слота) детект её не находит).
    single = len(words) == 1 and len(words[0]) == 1
    size_cap = BAR_SINGLE_MAX if single else max_size
    size = size_cap
    while size > 8:
        font = _font(size, bold=True)
        widths = [draw.textlength(word, font=font) for word in words]
        total = sum(widths) + word_gap * (len(words) - 1)
        _, top_ref, _, bottom_ref = draw.textbbox((0, 0), 'Ag', font=font)
        if total <= (right - left) * 0.92 and bottom_ref - top_ref <= size_cap:
            break
        size -= 1
    font = _font(size, bold=True)
    widths = [draw.textlength(word, font=font) for word in words]
    total = sum(widths) + word_gap * (len(words) - 1)
    _, top_ref, _, bottom_ref = draw.textbbox((0, 0), 'Ag', font=font)
    y = top + ((bottom - top) - (bottom_ref - top_ref)) / 2.0 - top_ref
    x = left + ((right - left) - total) / 2.0
    for word in words:
        draw.text((x, y), word, font=font, fill=fill)
        x += draw.textlength(word, font=font) + word_gap

# цвета (PIL: RGB)
COLOR_BACKDROP = (16, 18, 24)
COLOR_FRAME = (255, 255, 255)
COLOR_NEUTRAL_BG = (58, 65, 80)
COLOR_NEUTRAL_GRID = (74, 82, 100)
COLOR_SPRITE = (94, 116, 158)
COLOR_SPRITE_EDGE = (210, 220, 235)
COLOR_ACTIVE = (47, 107, 255)    # красный канал 47 < 115 -> активный слот (бот)
COLOR_LABEL = (255, 255, 255)
# Панель целей: параметры, подгнанные под OCR бота (T015, см. build/_t015_bar_exp.py)
# Подсказки OCR для конкретных имён: в разреженном окне (1 активный слот из 3,
# позиция слота 0) детект+rec читает «trophy» как «tropy», а «spider» — как
# «сspider» (кириллическое «с» с края кнопки); верхний регистр читается чисто
# (T015, build/_t015_case_test.py). Матчер бота нормализует регистр.
BAR_LABEL_HINTS = {'trophy': 'TROPHY', 'spider': 'SPIDER'}
BAR_UPPER_SHORT = True        # имена <= 2 знаков рисовать в верхнем регистре
BAR_WORD_GAP = 7              # px между словами (3 px детект склеивал: COATRACK)
BAR_INACTIVE = (217, 65, 65)  # неактивный слот (R >= 115: бот не тапает)
BAR_SLOT_RADIUS = 6           # радиус скругления слотов
BAR_BUTTON_INSET_X = 0.06     # доля ширины слота, оставляемая за краями кнопки
BAR_SINGLE_MAX = 28           # max size метки одиночной буквы (остальные — 20)

class Renderer:
    '''Рендер сцены карты из состояния: перерисовка на каждый запрос screencap.'''

    def __init__(self, scene: 'SceneData', root: 'Path', lang: 'str' = 'ru',
                 ru_names: 'dict[str, str] | None' = None):
        self.scene = scene
        self.lang = lang
        self.ru_names = ru_names if ru_names is not None else {}
        self.background = None
        background_path = find_background(root / 'dreamscape_scenes', scene.id)
        if background_path is not None:
            try:
                left, top, right, bottom = scene_frame()
                image = Image.open(background_path).convert('RGB')
                self.background = image.resize((right - left + 1, bottom - top + 1))
                self.background_pos = (left, top)
            except OSError:
                self.background = None

    def label_for(self, name: 'str') -> 'str':
        '''Метка предмета в языке стенда (FR-010): ru — первый вариант из
        dreamscape_ru_names.txt (есть в индексе бота), en/нет перевода —
        имя из данных карты. Буквенные предметы ('w' и т.п.) без перевода
        рисуются как есть.'''

        if self.lang == 'ru':
            return self.ru_names.get(normalise(name), name)
        return name

    def render(self, items: 'list', stage_index: 'int', stage_count: 'int', completed: 'bool') -> 'bytes':
        '''items: объекты с .name/.x_pct/.y_pct/.removed; PNG 720x1280.'''

        image = Image.new('RGB', (SCREEN_W, SCREEN_H), COLOR_BACKDROP)
        draw = ImageDraw.Draw(image)
        self._draw_scene(image, draw, items)
        self._draw_target_bar(draw, items)
        self._draw_stage_text(draw, stage_index, stage_count)
        if completed:
            image = self._apply_completion(image)
        buffer = io.BytesIO()
        image.save(buffer, format='PNG')
        return buffer.getvalue()

    def _draw_scene(self, image: 'Image.Image', draw: 'ImageDraw.ImageDraw', items: 'list'):
        left, top, right, bottom = scene_frame()
        if self.background is not None:
            image.paste(self.background, self.background_pos)
        else:
            draw.rectangle([left, top, right, bottom], fill=COLOR_NEUTRAL_BG)
            for grid_x in (1, 2):
                gx = left + (right - left) * grid_x / 3.0
                draw.line([(gx, top), (gx, bottom)], fill=COLOR_NEUTRAL_GRID, width=2)
            for grid_y in range(1, 6):
                gy = top + (bottom - top) * grid_y / 6.0
                draw.line([(left, gy), (right, gy)], fill=COLOR_NEUTRAL_GRID, width=2)
            draw.text((left + 14, top + 12), f'карта: {self.scene.id}',
                      font=_font(18, bold=False), fill=(150, 158, 175))
        for item in items:
            if item.removed:
                continue
            cx, cy = item_screen_center(item.x_pct, item.y_pct)
            half = SPRITE_SIZE / 2.0
            draw.rounded_rectangle([int(cx - half), int(cy - half), int(cx + half), int(cy + half)],
                                   radius=8, fill=COLOR_SPRITE, outline=COLOR_SPRITE_EDGE, width=2)
            label = self.label_for(item.name)
            font = _fit_font(draw, label, SPRITE_SIZE * 2.2, max_size=15, bold=False)
            left_t, top_t, right_t, bottom_t = draw.textbbox((0, 0), label, font=font)
            draw.text((cx - (right_t - left_t) / 2.0, cy + half + 3), label,
                      font=font, fill=COLOR_LABEL)
        self._draw_frame(draw)

    @staticmethod
    def _draw_frame(draw: 'ImageDraw.ImageDraw'):
        '''Белая рамка 2 px (detect_scene_rect: >=225 по всем каналам).'''

        left, top, right, bottom = scene_frame()
        draw.rectangle([left, top, right, top + 1], fill=COLOR_FRAME)
        draw.rectangle([left, bottom - 1, right, bottom], fill=COLOR_FRAME)
        draw.rectangle([left, top, left + 1, bottom], fill=COLOR_FRAME)
        draw.rectangle([right - 1, top, right, bottom], fill=COLOR_FRAME)

    def _draw_target_bar(self, draw: 'ImageDraw.ImageDraw', items: 'list'):
        rect = ref_rect_to_screen(COOP_TARGET_TEXT_RECT if self.scene.coop else TARGET_TEXT_RECT)
        rows = 2 if self.scene.coop else 1
        bar_left, bar_top = int(round(rect[0])), int(round(rect[1]))
        bar_right, bar_bottom = int(round(rect[2])), int(round(rect[3]))
        slot_w = (bar_right - bar_left) / 3.0
        slot_h = (bar_bottom - bar_top) / rows
        unremoved = [item for item in items if not item.removed]
        for row in range(rows):
            for column in range(3):
                slot = row * 3 + column
                x1 = int(round(bar_left + column * slot_w + slot_w * BAR_BUTTON_INSET_X))
                x2 = int(round(bar_left + (column + 1) * slot_w - slot_w * BAR_BUTTON_INSET_X))
                y1 = int(round(bar_top + row * slot_h + slot_h * 0.14))
                y2 = int(round(bar_top + (row + 1) * slot_h - slot_h * 0.14))
                button = [x1, y1, x2, y2]
                if slot < len(unremoved):
                    # активный слот: имя предмета, белая полоса-проба (14-34%) чистая
                    draw.rounded_rectangle(button, radius=BAR_SLOT_RADIUS, fill=COLOR_ACTIVE)
                    _bar_label(draw, _bar_text(self.label_for(unremoved[slot].name)), button,
                               COLOR_LABEL, max_size=20, word_gap=BAR_WORD_GAP)
                else:
                    # неактивный слот: ровный красный, БЕЗ текста — OCR не должен
                    # давать совпадений >= 0.82 (иначе бот не дойдёт до completion)
                    draw.rounded_rectangle(button, radius=BAR_SLOT_RADIUS, fill=BAR_INACTIVE)

    def _draw_stage_text(self, draw: 'ImageDraw.ImageDraw', stage_index: 'int', stage_count: 'int'):
        left, top, _, _ = ref_rect_to_screen(STAGE_TEXT_RECT)
        word = STAGE_WORDS[self.lang]
        text = f'{word} {stage_index + 1}-{stage_count}' if stage_count else f'{word} 1'
        draw.text((int(left) + 10, int(top) + 8), text, font=_font(24), fill=(235, 235, 235))

    def _apply_completion(self, image: 'Image.Image') -> 'Image.Image':
        '''Полноэкранный оверлей completion: тёмная вуаль + крупная фраза.'''

        phrase = COMPLETION_PHRASES[self.lang]
        left, top, right, bottom = scene_frame()
        overlay = Image.new('RGBA', (SCREEN_W, SCREEN_H), (0, 0, 0, 0))
        ImageDraw.Draw(overlay).rectangle([left + 2, top + 2, right - 2, bottom - 2],
                                          fill=(10, 12, 18, 184))
        merged = Image.alpha_composite(image.convert('RGBA'), overlay).convert('RGB')
        draw = ImageDraw.Draw(merged)
        font = _font(52)
        left_t, top_t, right_t, bottom_t = draw.textbbox((0, 0), phrase, font=font)
        x = (SCREEN_W - (right_t - left_t)) / 2.0
        y = SCREEN_H * 0.42
        draw.text((x + 3, y + 3), phrase, font=font, fill=(20, 20, 20))
        draw.text((x, y), phrase, font=font, fill=(255, 255, 255))
        return merged
