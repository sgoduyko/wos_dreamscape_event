'''Interactive coordinate learning: point picker and learned coordinates.'''

from __future__ import annotations
import base64
import json
import re
import time
import cv2
import dreamscape_bot as _bot
from .constants import POST_TAP_SETTLE_SECONDS, SCENE_RECT
from .errors import DreamscapeError
from .maps import ALL_ITEMS
from .adb import discover_touchscreen, pixel_to_scene_percent, tap_screen, wait_for_touch
from .targets import scaled_rect


def _atomic_write_json(path: 'Path', payload: 'dict'):
    temporary = path.with_name(path.name + '.tmp')
    try:
        with open(temporary, 'w', encoding='utf-8') as handle:
            handle.write(json.dumps(payload, ensure_ascii=False, indent=2) + '\n')
        temporary.replace(path)
    except OSError as exc:
        raise DreamscapeError(f'Unable to save {path.name}: {exc}') from exc

def save_learned_coordinate(cards_dir: 'Path', scene: 'dict', item: 'str', percent: 'tuple[float, float]'):
    '''Persist one coordinate into the single source: cards/<id>/cords/coords.json (+ metadata).'''

    scene_dir = cards_dir / scene['id']
    coords_path = scene_dir / 'cords' / 'coords.json'
    try:
        coords = json.loads(coords_path.read_text(encoding='utf-8-sig'))
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise DreamscapeError(f'Не читается {coords_path}: {exc}') from exc
    if not isinstance(coords, dict):
        raise DreamscapeError(f'{coords_path}: ожидался объект {{предмет: [x, y]}}')
    is_new = item not in coords
    coords[item] = [round(float(percent[0]), 4), round(float(percent[1]), 4)]
    _atomic_write_json(coords_path, coords)
    meta_path = scene_dir / 'metadata.json'
    try:
        metadata = json.loads(meta_path.read_text(encoding='utf-8-sig'))
    except (OSError, UnicodeError, json.JSONDecodeError):
        metadata = None  # defensive: without readable metadata only the coordinate is persisted
    if isinstance(metadata, dict):
        items = metadata.get('items')
        if isinstance(items, list) and is_new and item not in items:
            items.append(item)
        stats = metadata.get('stats')
        if isinstance(stats, dict):
            stats['unified'] = len(coords)
            if is_new:
                stats['learned'] = int(stats.get('learned', 0)) + 1
        _atomic_write_json(meta_path, metadata)
def _enable_dpi_awareness():
    try:
        import ctypes
        ctypes.windll.shcore.SetProcessDpiAwareness(1)
    except Exception:
        pass

def pick_point_tk(scene_bgr, item: 'str', master=None) -> 'tuple[int, int] | None':
    '''Show the scene scaled to fit the screen; return the click in scene pixels.'''

    import tkinter as tk
    own_root = master is None
    if own_root:
        _enable_dpi_awareness()
        window = tk.Tk()
    else:
        window = tk.Toplevel(master)
    window.title(f'Где предмет: {item}?')
    screen_w = window.winfo_screenwidth()
    screen_h = window.winfo_screenheight()
    crop_h, crop_w = scene_bgr.shape[:2]
    scale = min((screen_h - 190) / crop_h, (screen_w - 80) / crop_w, 1.6)
    scale = max(scale, 0.2)
    preview = cv2.resize(scene_bgr, (max(1, int(crop_w * scale)), max(1, int(crop_h * scale))), interpolation=cv2.INTER_AREA if scale < 1 else cv2.INTER_LINEAR)
    ok, encoded = cv2.imencode('.png', preview)
    photo = tk.PhotoImage(master=window, data=base64.b64encode(encoded.tobytes()).decode('ascii'), format='png')
    tk.Label(window, text=f'Кликните по предмету «{item}»   ·   Esc — пропустить', font=('Segoe UI', 13, 'bold'), bg='#ffd84d', fg='#222', padx=10, pady=8).pack(fill='x')
    canvas = tk.Canvas(window, width=preview.shape[1], height=preview.shape[0], highlightthickness=0, cursor='crosshair')
    canvas.pack()
    canvas.create_image(0, 0, image=photo, anchor='nw')
    canvas.image = photo
    result = []
    def accept(event):
        result.append((int(round(event.x / scale)), int(round(event.y / scale))))
        window.destroy()

    canvas.bind('<Button-1>', accept)
    window.bind('<Escape>', (lambda _e: window.destroy()))
    window.protocol('WM_DELETE_WINDOW', window.destroy)
    window.update_idletasks()
    x = max(0, (screen_w - window.winfo_width()) // 2)
    y = max(0, (screen_h - window.winfo_height()) // 2 - 20)
    window.geometry(f'+{x}+{y}')
    window.attributes('-topmost', True)
    window.lift()
    window.focus_force()
    window.bell()
    if own_root:
        window.mainloop()
    else:
        window.grab_set()
        window.wait_window()
    if result:
        return result[0]

def choose_point_on_screenshot(image, item: 'str', layout_y_offset) -> 'tuple[int, int]':
    '''Show the scene and return the clicked point in screenshot pixels.'''

    height, width = image.shape[:2]
    left, top, right, bottom = scaled_rect(width, height, SCENE_RECT, layout_y_offset)
    left, top = max(0, left), max(0, top)
    right, bottom = min(width, right), min(height, bottom)
    scene = image[top:bottom, left:right]
    if scene.size == 0:
        raise DreamscapeError('Unable to display the scene for coordinate learning.')
    picker = _bot.POINT_PICKER or pick_point_tk
    point = picker(scene, item)
    if point is None:
        raise DreamscapeError('Coordinate learning was cancelled.')
    return left + point[0], top + point[1]

def learn_item_coordinate(adb: 'str', serial: 'str', scene: 'dict', item: 'str', image, width: 'int', height: 'int', layout_y_offset: 'int', cards_dir: 'Path', touch_profile: 'dict | None') -> 'dict | None':
    '''Teach one missing item using a phone touch or clickable screenshot.'''

    display_name = item if re.search('[а-я]', item) else item.title()
    print(f'Не знаю где: {display_name!r}')
    local_emulator = serial.startswith(('127.0.0.1:', 'localhost:', 'emulator-'))
    profile = touch_profile
    use_screenshot = local_emulator
    if not use_screenshot and profile is None:
        try:
            profile = discover_touchscreen(adb, serial)
        except DreamscapeError:
            use_screenshot = True
    if use_screenshot:
        print('  Откроется снимок сцены. Кликни мышью по предмету — скрипт сохранит место и нажмёт его через ADB.')
    else:
        print('  Ткни по предмету на телефоне — касание сохранится в базе.')
    for _ in range(3):
        if use_screenshot:
            point = choose_point_on_screenshot(image, display_name, layout_y_offset)
        else:
            assert profile is not None
            point = wait_for_touch(adb, serial, profile, width, height)
        percent = pixel_to_scene_percent(width, height, point, layout_y_offset)
        if percent is None:
            print(f'  Касание ({point[0]}, {point[1]}) вне игровой картинки. Попробуй ещё раз.')
            continue
        _bot.save_learned_coordinate(cards_dir, scene, item, percent)
        scene['coords'][item] = percent
        scene['items'].add(item)
        if item not in ALL_ITEMS:
            ALL_ITEMS.append(item)
            ALL_ITEMS.sort()
        print(f'  Новый предмет {display_name!r} сохранён по месту клика ({point[0]}, {point[1]}).')
        if use_screenshot:
            tap_screen(adb, serial, point[0], point[1])
            time.sleep(POST_TAP_SETTLE_SECONDS)
        return profile
    raise DreamscapeError('Learning cancelled after three taps outside the picture.')
