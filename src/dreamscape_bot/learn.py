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
from .maps import ALL_ITEMS, MAPS
from .names import normalise
from .adb import discover_touchscreen, pixel_to_scene_percent, tap_screen, wait_for_touch
from .targets import scaled_rect


def load_learned_coordinates(path: 'Path') -> 'int':
    '''Merge user-taught item coordinates into the bundled map snapshot.'''

    if not path.exists():
        return 0
    try:
        payload = json.loads(path.read_text(encoding='utf-8'))
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise DreamscapeError(f'Unable to read {path.name}: {exc}') from exc
    maps_payload = payload.get('maps', {}) if isinstance(payload, dict) else {}
    if not isinstance(maps_payload, dict):
        raise DreamscapeError(f'Invalid learned-coordinate file: {path.name}')
    scenes_by_id = {scene['id']: scene for scene in MAPS}
    loaded = 0
    for map_id, item_coords in maps_payload.items():
        scene = scenes_by_id.get(str(map_id))
        if scene is not None:
            if not isinstance(item_coords, dict):
                continue
            for item_name, value in item_coords.items():
                item = normalise(str(item_name))
                if item and isinstance(value, (list, tuple)):
                    if len(value) != 2:
                        continue
                    try:
                        px, py = float(value[0]), float(value[1])
                    except (TypeError, ValueError):
                        continue
                    if 0.0 <= px <= 100.0:
                        if not 0.0 <= py <= 100.0:
                            continue
                    scene['coords'][item] = px, py
                    scene['items'].add(item)
                    loaded += 1
        continue
    ALL_ITEMS[:] = sorted({item for scene in MAPS for item in scene['items']})
    return loaded

def save_learned_coordinate(path: 'Path', scene: 'dict', item: 'str', percent: 'tuple[float, float]'):
    '''Persist one coordinate without modifying the Python program itself.'''

    payload = {'version': 1, 'maps': {}}
    if path.exists():
        try:
            existing = json.loads(path.read_text(encoding='utf-8'))
            if isinstance(existing, dict):
                payload = existing
        except (OSError, UnicodeError, json.JSONDecodeError):
            pass
    maps_payload = payload.setdefault('maps', {})
    if not isinstance(maps_payload, dict):
        maps_payload = {}
        payload['maps'] = maps_payload
    scene_payload = maps_payload.setdefault(scene['id'], {})
    if not isinstance(scene_payload, dict):
        scene_payload = {}
        maps_payload[scene['id']] = scene_payload
    scene_payload[item] = [round(percent[0], 4), round(percent[1], 4)]
    payload['version'] = 1
    temporary = path.with_suffix(path.suffix + '.tmp')
    try:
        temporary.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
        temporary.replace(path)
    except OSError as exc:
        raise DreamscapeError(f'Unable to save {path.name}: {exc}') from exc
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

def learn_item_coordinate(adb: 'str', serial: 'str', scene: 'dict', item: 'str', image, width: 'int', height: 'int', layout_y_offset: 'int', learned_path: 'Path', touch_profile: 'dict | None') -> 'dict | None':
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
        _bot.save_learned_coordinate(learned_path, scene, item, percent)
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
