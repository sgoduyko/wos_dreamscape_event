'''Смоук ADB-поверхности стенда события (T013, contracts/cli.md §Makefile).

Запускает стенд (event/event_emulator.py, --no-window) как subprocess на
выбранном порту и проверяет ADB-поверхность БЕЗ бота:

  1. стенд поднят на solo-карте с 3+ предметами (порт из --port);
  2. adb connect 127.0.0.1:<port> -> "connected";
  3. adb devices -l -> "127.0.0.1:<port> device product:DreamscapeStand";
  4. adb exec-out screencap -p -> PNG 720x1280 (b'\\x89PNG'), рамка
     детектируется правилом detect_scene_rect из src/;
  5. adb shell input tap <x> <y> по предмету -> rc=0, следующий
     скриншот без этого предмета;
  6. 10 тапов в пустые зоны -> сцены без изменений (SC-003);
  7. стоп стенда, отчёт PASS/FAIL, rc=0.

Запуск из корня репо:  make event-smoke [PORT=5553]
(интерпретатор build/.venv, там есть PIL/cv2/numpy; стенд запускается
тем же интерпретатором).
'''

from __future__ import annotations

import argparse
import io
import socket
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(ROOT / 'src'))

from scene_render import (  # noqa: E402
    grid_position,
    item_screen_center,
    load_coord_overrides,
    load_learned,
    load_maps,
    normalise,
)

ADB = ROOT / 'adb.exe'
SERIAL_TIMEOUT = 30.0
PORT_WAIT_SECONDS = 30.0
STOP_WAIT_SECONDS = 15.0


def _reconfigure_console() -> 'None':
    '''Консоль - CP866 (R12), независимо от текущей кодовой страницы.'''

    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding='cp866', errors='replace')
        except (OSError, ValueError, AttributeError):
            pass


def safe_print(message: 'str') -> 'None':
    '''CP866-безопасная печать (R12): что не влезает - заменяем, не падаем.'''

    print(message.encode('cp866', 'replace').decode('cp866'), flush=True)


def adb_run(args: 'list[str]') -> 'tuple[int, bytes]':
    result = subprocess.run([str(ADB), *args], capture_output=True, timeout=SERIAL_TIMEOUT)
    return result.returncode, result.stdout


def port_is_free(port: 'int') -> 'bool':
    '''Bind-проба БЕЗ SO_REUSEADDR: False, если порт уже слушает кто-то.'''

    probe = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    try:
        probe.bind(('127.0.0.1', port))
        return True
    except OSError:
        return False
    finally:
        probe.close()


def wait_for_port(port: 'int', seconds: 'float') -> 'bool':
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        probe = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        probe.settimeout(0.5)
        try:
            probe.connect(('127.0.0.1', port))
            probe.close()
            return True
        except OSError:
            time.sleep(0.2)
        finally:
            probe.close()
    return False


def pick_smoke_map(maps: 'list') -> 'object | None':
    '''Дефолтная solo-карта (первая в index.json) с 3+ предметами на 1-м этапе.'''

    for scene in maps:
        if scene.coop:
            continue
        stage = scene.stages[0] if scene.stages else scene.items
        if len(stage) >= 3:
            return scene
    return None


def stage_one_centers(scene) -> 'list[tuple[str, float, float]]':
    '''Позиции предметов 1-го этапа: тот же детерминированный порядок,
    что EventState._stage_items_plain (сортировка по normalise, сетка для
    предметов без координат). Возврат: [(имя, cx, cy)] в пикселях 720x1280.'''

    stage = scene.stages[0] if scene.stages else scene.items
    names = sorted(stage, key=lambda name: (normalise(name), name))
    centers = []
    grid_free = 0
    for name in names:
        position = scene.position(name)
        if position is None:
            position = grid_position(grid_free)
            grid_free += 1
        cx, cy = item_screen_center(*position)
        centers.append((name, cx, cy))
    return centers


# 10 тапов вне белой рамки (82..638 x 140..1048) и вне target-bar:
# тёмный backdrop - hit-test (R9) гарантированно мимо (SC-003).
DEAD_ZONES = ((10, 60), (710, 60), (10, 1200), (710, 1200), (20, 600),
              (700, 600), (360, 60), (360, 1270), (50, 1120), (670, 1120))


def main() -> 'int':
    parser = argparse.ArgumentParser(description='Смоук ADB-поверхности стенда события (без бота).')
    parser.add_argument('--port', type=int, default=5553, help='TCP-порт стенда (def 5553)')
    parser.add_argument('--map', default=None, help='карта стенда (def: первая solo с 3+ предметами)')
    parser.add_argument('--lang', choices=('ru', 'en'), default=None,
                        help='язык подписок стенда (def: как у стенда — ru)')
    args = parser.parse_args()
    port = args.port
    serial = f'127.0.0.1:{port}'

    checks: 'list[tuple[str, bool, str]]' = []

    def check(number: 'int', name: 'str', ok: 'bool', detail: 'str') -> 'bool':
        checks.append((f'{number}. {name}', bool(ok), detail))
        return ok

    # --- данные: карта с 3+ предметами (та же загрузка, что у стенда) ---
    try:
        maps = load_maps(ROOT / 'dreamscape_maps',
                         load_learned(ROOT / 'dreamscape-learned.json'),
                         load_coord_overrides(ROOT / 'src' / 'dreamscape_bot' / 'maps.py'))
    except (OSError, ValueError) as exc:
        safe_print(f'ошибка: данные карт: {exc}')
        return 1
    scene = None
    if args.map:
        from event_emulator import resolve_map
        try:
            scene = resolve_map(maps, args.map)
        except LookupError as exc:
            safe_print(f'ошибка: {exc}')
            return 1
    else:
        scene = pick_smoke_map(maps)
    if scene is None:
        safe_print('ошибка: нет solo-карты с 3+ предметами на 1-м этапе')
        return 1
    centers = stage_one_centers(scene)
    if len(centers) < 3:
        safe_print(f'ошибка: карта {scene.id}: на 1-м этапе меньше 3 предметов')
        return 1

    # --- 1. поднимает стенд ---
    if not port_is_free(port):
        check(1, f'стенд поднят: карта {scene.id}, {len(centers)} предметов, порт {port}',
              False, f'порт {port} уже занят другим процессом; остановите его и повторите')
        for number in range(2, 8):
            check(number, 'пропущено (порт занят)', False, '')
        safe_print_report(checks)
        return 1
    stand_log = ROOT / 'logs' / 'event-smoke-stand.log'
    stand_log.parent.mkdir(parents=True, exist_ok=True)
    stand_log_file = stand_log.open('w', encoding='utf-8')
    stand_args = [sys.executable, str(ROOT / 'event' / 'event_emulator.py'),
                  '--map', scene.id, '--port', str(port), '--no-window']
    if args.lang:
        stand_args += ['--lang', args.lang]
    stand = subprocess.Popen(stand_args,
                             cwd=ROOT, stdout=stand_log_file, stderr=subprocess.STDOUT)
    port_up = wait_for_port(port, PORT_WAIT_SECONDS) and stand.poll() is None
    check(1, f'стенд поднят: карта {scene.id}, {len(centers)} предметов, порт {port}',
          port_up,
          '' if port_up else f'порт не открыт за {PORT_WAIT_SECONDS:.0f} c '
                             f'(rc={stand.returncode}, лог: {stand_log.name})')

    if port_up:
        target_name, target_x, target_y = centers[0]

        # --- 2. adb connect ---
        try:
            rc, out = adb_run(['connect', serial])
            check(2, f'adb connect {serial}', rc == 0 and b'connected' in out,
                  f'rc={rc}, {out.strip().decode("utf-8", "replace")!r}')
        except (OSError, subprocess.TimeoutExpired) as exc:
            check(2, f'adb connect {serial}', False, repr(exc))

        # --- 3. adb devices -l ---
        try:
            rc, out = adb_run(['devices', '-l'])
            text = out.decode('utf-8', 'replace')
            line = next((line for line in text.splitlines()
                         if line.startswith(serial + ' ') and 'product:DreamscapeStand' in line), '')
            check(3, 'adb devices -l: product:DreamscapeStand',
                  rc == 0 and ' device ' in line and 'product:DreamscapeStand' in line,
                  line.strip() or f'rc={rc}: {text.strip()!r}')
        except (OSError, subprocess.TimeoutExpired) as exc:
            check(3, 'adb devices -l: product:DreamscapeStand', False, repr(exc))

        # --- 4. screencap: PNG 720x1280 + рамка ---
        png = b''
        img = None
        try:
            rc, png = adb_run(['-s', serial, 'exec-out', 'screencap', '-p'])
            png_ok = rc == 0 and png.startswith(b'\x89PNG')
            rect = None
            size = 'нет данных'
            if png_ok:
                import cv2
                import numpy as np
                from dreamscape_bot.targets import detect_scene_rect
                img = cv2.imdecode(np.frombuffer(png, dtype=np.uint8), cv2.IMREAD_COLOR)
                size = f'{img.shape[1]}x{img.shape[0]}'
                rect = detect_scene_rect(img) if img is not None else None
            check(4, f'screencap: PNG {size}, рамка детектируется',
                  png_ok and img is not None and img.shape[:2] == (1280, 720) and rect is not None,
                  f'rc={rc}, {len(png)} байт, {size}, rect={rect}')
        except (OSError, subprocess.TimeoutExpired, ImportError) as exc:
            check(4, 'screencap: PNG 720x1280, рамка детектируется', False, repr(exc))

        # --- 5. тап по предмету: rc=0, предмет исчез ---
        png_after = png
        if not png.startswith(b'\x89PNG'):
            check(5, 'tap по предмету: rc=0, предмет исчез', False, 'нет PNG из п. 4')
        else:
            try:
                rc, out = adb_run(['-s', serial, 'shell', 'input', 'tap',
                                   str(int(round(target_x))), str(int(round(target_y)))])
                _, png_after = adb_run(['-s', serial, 'exec-out', 'screencap', '-p'])
                from PIL import Image
                before = Image.open(io.BytesIO(png)).load()
                after = Image.open(io.BytesIO(png_after)).load()
                gone = (png_after != png) and (before[int(round(target_x)), int(round(target_y))]
                                               != after[int(round(target_x)), int(round(target_y))])
                check(5, f'tap по {target_name!r}: rc=0, предмет исчез',
                      rc == 0 and gone,
                      f'rc={rc}, tap=({int(round(target_x))}, {int(round(target_y))}), '
                      f'изменение сцены: {png_after != png}')
            except (OSError, subprocess.TimeoutExpired) as exc:
                check(5, 'tap по предмету: rc=0, предмет исчез', False, repr(exc))

        # --- 6. 10 тапов в пустые зоны: без изменений (SC-003) ---
        try:
            baseline = png_after
            tap_rcs = []
            for x, y in DEAD_ZONES:
                rc, _out = adb_run(['-s', serial, 'shell', 'input', 'tap', str(x), str(y)])
                tap_rcs.append(rc)
            _, png_idle = adb_run(['-s', serial, 'exec-out', 'screencap', '-p'])
            check(6, '10 тапов в пустые зоны: сцена без изменений (SC-003)',
                  all(rc == 0 for rc in tap_rcs) and png_idle == baseline,
                  f'rc={tap_rcs}, сцены равны: {png_idle == baseline}')
        except (OSError, subprocess.TimeoutExpired) as exc:
            check(6, '10 тапов в пустые зоны: сцена без изменений (SC-003)', False, repr(exc))

    # --- 7. стоп стенда ---
    try:
        if stand.poll() is None:
            stand.terminate()
            try:
                stand.wait(timeout=STOP_WAIT_SECONDS)
                stopped = True
            except subprocess.TimeoutExpired:
                stand.kill()
                stand.wait(timeout=STOP_WAIT_SECONDS)
                stopped = False
        else:
            stopped = stand.returncode == 0
        try:
            adb_run(['disconnect', serial])
        except (OSError, subprocess.TimeoutExpired):
            pass
        check(7, 'стоп стенда, adb disconnect', stopped,
              f'returncode={stand.returncode}')
    except Exception as exc:  # noqa: BLE001 - отчёт всё равно нужен
        check(7, 'стоп стенда, adb disconnect', False, repr(exc))
    finally:
        try:
            stand_log_file.close()
        except Exception:  # noqa: BLE001
            pass

    # --- отчёт ---
    return safe_print_report(checks)


def safe_print_report(checks: 'list[tuple[str, bool, str]]') -> 'int':
    safe_print('Смоук ADB-поверхности стенда события:')
    failed = 0
    for name, ok, detail in checks:
        safe_print(f'  [{"PASS" if ok else "FAIL"}] {name}' + (f' - {detail}' if detail else ''))
        failed += 0 if ok else 1
    verdict = 'PASS' if failed == 0 and len(checks) == 7 else 'FAIL'
    safe_print(f'Итог: {verdict} ({len(checks) - failed}/{len(checks)} пунктов)')
    return 0 if verdict == 'PASS' else 1


if __name__ == '__main__':
    _reconfigure_console()
    sys.exit(main())
