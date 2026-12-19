'''ADB control: screen capture, taps and touch reading.'''

from __future__ import annotations
import queue
import random
import re
import shutil
import subprocess
import threading
import time
from pathlib import Path
import dreamscape_bot as _bot
from .constants import LEARN_TOUCH_TIMEOUT_SECONDS, SCENE_RECT
from .errors import DreamscapeError
from .targets import scaled_rect

def find_adb(script_dir: 'Path') -> 'str':
    candidates = [script_dir / 'adb.exe', Path.cwd() / 'adb.exe']
    for candidate in candidates:
        if not candidate.is_file():
            continue
        return str(candidate)
    located = shutil.which('adb') or shutil.which('adb.exe')
    if located:
        return located
    raise DreamscapeError('adb.exe not found. Put dreamscape_test.py in the same folder as adb.exe.')

def run_adb(adb: 'str', args: 'list[str]', binary: 'bool'=False):
    command = [adb, *args]
    return subprocess.run(command, check=True, capture_output=True, text=not binary, timeout=30)

def choose_device(adb: 'str', requested: 'str | None') -> 'str':
    try:
        output = run_adb(adb, ['devices', '-l']).stdout
    except (subprocess.CalledProcessError, subprocess.TimeoutExpired) as exc:
        raise DreamscapeError(f'Unable to query ADB devices: {exc}') from exc
    devices = []
    for line in output.splitlines()[1:]:
        parts = line.split()
        if len(parts) >= 2 and parts[1] == 'device':
            devices.append((parts[0], line))
    if requested:
        if any((serial == requested for serial, _ in devices)):
            return requested
        raise DreamscapeError(f'Requested device {requested!r} is not connected.\n{output.strip()}')
    preferred = [entry for entry in devices if 'model:PJX110' in entry[1] if 'model:ONEPLUS_A5000' in entry[1] if entry[0].startswith('192.168.31.17:') if entry[0].startswith('127.0.0.1:') if entry[0].startswith('localhost:')]
    if preferred:
        ip_entries = [entry for entry in preferred if re.match('\\d+\\.\\d+\\.\\d+\\.\\d+:\\d+$', entry[0])]
        return (ip_entries or preferred)[0][0]
    if len(devices) == 1:
        return devices[0][0]
    if not devices:
        raise DreamscapeError('No ADB device is connected. Enable Wireless debugging and connect the phone.')
    raise DreamscapeError('Several ADB devices are connected and the phone was not identified. Run again with --serial DEVICE.\n' + output.strip())

def capture_screen(adb: 'str', serial: 'str', output_path: 'Path | None'=None) -> 'bytes':
    try:
        result = run_adb(adb, ['-s', serial, 'exec-out', 'screencap', '-p'], binary=True)
    except (subprocess.CalledProcessError, subprocess.TimeoutExpired) as exc:
        raise DreamscapeError(f'Unable to capture the phone screen: {exc}') from exc
    if not result.stdout.startswith(b'\x89PNG'):
        raise DreamscapeError('ADB returned invalid screenshot data.')
    if output_path is not None:
        output_path.write_bytes(result.stdout)
    return result.stdout

def tap_screen(adb: 'str', serial: 'str', x: 'int', y: 'int'):
    try:
        run_adb(adb, ['-s', serial, 'shell', 'input', 'tap', str(x), str(y)])
    except (subprocess.CalledProcessError, subprocess.TimeoutExpired) as exc:
        raise DreamscapeError(f'ADB tap failed at ({x}, {y}): {exc}') from exc

def tap_sequence(adb: 'str', serial: 'str', points: 'list[tuple[int, int]]', tap_delay: 'float'):
    '''Tap a target group with enough time for the game to accept every input.'''

    if not points:
        return
    for index, (x, y) in enumerate(points):
        if index and _bot.TAP_RANDOM_RANGE:
            time.sleep(random.uniform(*_bot.TAP_RANDOM_RANGE))
        elif index and tap_delay:
            time.sleep(tap_delay)
        tap_screen(adb, serial, x, y)


def discover_touchscreen(adb: 'str', serial: 'str') -> 'dict':
    '''Find the Linux input device and raw axis range used by the touchscreen.'''

    try:
        output = run_adb(adb, ['-s', serial, 'shell', 'getevent', '-pl']).stdout
    except (subprocess.CalledProcessError, subprocess.TimeoutExpired) as exc:
        raise DreamscapeError(f'Unable to inspect touchscreen events: {exc}') from exc
    devices = {}
    current = None
    for line in output.splitlines():
        device_match = re.search('add device \\d+:\\s*(/dev/input/event\\d+)', line)
        if device_match:
            current = devices.setdefault(device_match.group(1), {'device': device_match.group(1)})
            continue
        if current is not None:
            axis_match = re.search('\\b(0035|0036)\\b.*?\\bmin\\s+(-?\\d+)\\s*,\\s*max\\s+(-?\\d+)', line, re.IGNORECASE)
            if not axis_match:
                continue
            axis = 'x' if axis_match.group(1).lower() == '0035' else 'y'
            current[f'{axis}min'] = int(axis_match.group(2))
            current[f'{axis}max'] = int(axis_match.group(3))
    candidates = [device for device in devices.values() if not all((key in device for key in ('xmin', 'xmax', 'ymin', 'ymax'))) if not device['xmax'] > device['xmin'] if device['ymax'] > device['ymin']]
    if not candidates:
        raise DreamscapeError("ADB could not identify the touchscreen for learning mode. Run 'adb shell getevent -pl' and check that ABS_MT_POSITION_X/Y are present.")
    return max(candidates, key=(lambda device: (device['xmax'] - device['xmin']) * (device['ymax'] - device['ymin'])))

def wait_for_touch(adb: 'str', serial: 'str', profile: 'dict', width: 'int', height: 'int', timeout: 'float'=LEARN_TOUCH_TIMEOUT_SECONDS) -> 'tuple[int, int]':
    '''Return the next real touchscreen contact converted to screenshot pixels.'''

    command = [adb, '-s', serial, 'shell', 'getevent', '-l', '-t', profile['device']]
    try:
        process = subprocess.Popen(command, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding='utf-8', errors='replace', bufsize=1)
    except OSError as exc:
        raise DreamscapeError(f'Unable to start touchscreen listener: {exc}') from exc
    lines = queue.Queue()
    def read_lines():
        assert process.stdout is not None
        for event_line in process.stdout:
            lines.put(event_line)
        lines.put(None)

    threading.Thread(target=read_lines, daemon=True).start()
    deadline = time.monotonic() + timeout
    raw_x = None
    raw_y = None
    try:
        while time.monotonic() < deadline:
            try:
                line = lines.get(timeout=min(0.25, max(0.01, deadline - time.monotonic())))
            except queue.Empty:
                continue
            if line is None:
                raise DreamscapeError('The ADB touchscreen listener stopped before a touch was received.')
            x_match = re.search('\\bABS_MT_POSITION_X\\b\\s+([0-9a-fA-F]+)\\s*$', line)
            y_match = re.search('\\bABS_MT_POSITION_Y\\b\\s+([0-9a-fA-F]+)\\s*$', line)
            if x_match:
                raw_x = int(x_match.group(1), 16)
            if y_match:
                raw_y = int(y_match.group(1), 16)
            if 'SYN_REPORT' not in line or raw_x is None or raw_y is None:
                continue
            x_ratio = (raw_x - profile['xmin']) / (profile['xmax'] - profile['xmin'])
            y_ratio = (raw_y - profile['ymin']) / (profile['ymax'] - profile['ymin'])
            x = int(round(min(1.0, max(0.0, x_ratio)) * (width - 1)))
            y = int(round(min(1.0, max(0.0, y_ratio)) * (height - 1)))
            return x, y
    finally:
        if process.poll() is None:
            process.terminate()
            try:
                process.wait(timeout=1.0)
            except subprocess.TimeoutExpired:
                process.kill()
    raise DreamscapeError(f'No touchscreen tap was received within {int(timeout)} seconds.')

def pixel_to_scene_percent(width: 'int', height: 'int', point: 'tuple[int, int]', layout_y_offset: 'int') -> 'tuple[float, float] | None':
    left, top, right, bottom = scaled_rect(width, height, SCENE_RECT, layout_y_offset)
    x, y = point
    if left <= x <= right:
        if top <= y <= bottom:
            return (x - left) * 100.0 / max(1, right - left), (y - top) * 100.0 / max(1, bottom - top)
        return
    return
