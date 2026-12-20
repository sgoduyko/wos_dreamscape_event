'''Эмулятор события Dreamscape: фиктивный ADB-устройство для dev-стенда.

Отдаёт карту из dreamscape_maps/ как ADB-устройство на 127.0.0.1:<port>,
чтобы неизменённый бот (src/dreamscape_bot, FR-005) прогонялся против него:

  * exec:screencap -p      -> PNG 720x1280 текущей сцены (scene_render.py)
  * shell input tap X Y    -> детерминированный hit-test (R9), предмет убран
  * прочие сервисы         -> немедленный CLSE
  * язык подписок сцены    -> --lang ru (def; из dreamscape_ru_names.txt) | en
  * авто-регистрация в adb-сервере: после bind+listen стенд сам делает
    `adb connect 127.0.0.1:<port>` (best-effort, adb.exe из корня репо),
    чтобы сразу быть в `adb devices` у бота/GUI

Состояние — только в памяти процесса (R11): стенд ничего не пишет в данные
репо (FR-005); журнал сессии — logs/event-<ts>.log (UTF-8), статусы консоли
CP866-безопасные (R12). Wire-контракт: specs/001-event-emulator/contracts/
adb-device.md (апробирован против adb.exe 37.0.1, research.md R2-R5).

Запуск:
  python event/event_emulator.py --map market [--port 5553] [--once]
                                 [--no-window] [--ghost <label>]
Коды возврата: 0 - нормальная остановка (Ctrl+C или --once); 1 - ошибка
(карта/порт/данные); 2 - ошибка аргументов (argparse).
'''

from __future__ import annotations

import argparse
import os
import re
import socket
import struct
import subprocess
import sys
import threading
import time
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from scene_render import (  # noqa: E402
    Renderer,
    SceneData,
    grid_position,
    item_screen_center,
    load_coord_overrides,
    load_learned,
    load_maps,
    load_ru_names,
    normalise,
)

ROOT = Path(__file__).resolve().parents[1]

# --- aprotocol (contracts/adb-device.md; захват adb.exe 37.0.1, R2/R5) ---
A_CNXN = 0x4e584e43
A_OPEN = 0x4e45504f
A_OKAY = 0x59414b4f
A_CLSE = 0x45534c43
A_WRTE = 0x45545257
A_PING = 0x50494e47
A_PONG = 0x504f4e47
A_VERSION = 0x01000001
A_MAX_DATA = 0x00100000
HEADER = struct.Struct('<6I')  # command, arg0, arg1, data_length, data_check, magic
CHUNK_SIZE = 65536             # чанки WRTE <= 64 КБ
WRTE_ACK_TIMEOUT = 15.0        # WRTE без ACK - стрим рвётся
IDLE_TIMEOUT = 900.0           # аварийный idle-таймаут соединения
DEVICE_BANNER = (
    b'device::ro.product.name=DreamscapeStand;'
    b'ro.product.model=DreamscapeStand;'
    b'ro.product.device=dreamscape;'
    b'ro.adb.secure=0;'
    b'features=shell_v2,cmd,stat_v2,ls_v2'
)


class AdbProtocolError(Exception):
    '''Повреждённый кадр (magic/data_length) или закрытый сокет.'''


class Frame:
    __slots__ = ('command', 'arg0', 'arg1', 'payload')

    def __init__(self, command: 'int', arg0: 'int', arg1: 'int', payload: 'bytes'):
        self.command = command
        self.arg0 = arg0
        self.arg1 = arg1
        self.payload = payload


def encode_frame(command: 'int', arg0: 'int', arg1: 'int', payload: 'bytes' = b'') -> 'bytes':
    '''24-байтный LE-кадр: magic = command ^ 0xFFFFFFFF, data_check = сумма payload.'''

    check = sum(payload) & 0xFFFFFFFF
    return HEADER.pack(command, arg0, arg1, len(payload), check, command ^ 0xFFFFFFFF) + payload


def decode_header(raw: 'bytes') -> 'tuple[int, int, int, int, int, int]':
    command, arg0, arg1, data_length, _check, magic = HEADER.unpack(raw)
    if magic != command ^ 0xFFFFFFFF:
        raise AdbProtocolError(f'magic 0x{magic:08x} != command 0x{command:08x} ^ 0xFFFFFFFF')
    if data_length > A_MAX_DATA:
        raise AdbProtocolError(f'data_length {data_length} больше max {A_MAX_DATA}')
    return command, arg0, arg1, data_length, _check, magic


class SessionLog:
    '''Журнал сессии: logs/event-<ts>.log (UTF-8) + консоль (CP866, R12).'''

    def __init__(self, logs_dir: 'Path'):
        logs_dir.mkdir(parents=True, exist_ok=True)
        stamp = datetime.now().strftime('%Y%m%d-%H%M%S')
        self.path = logs_dir / f'event-{stamp}.log'
        self._handle = self.path.open('w', encoding='utf-8')
        self._lock = threading.Lock()
        self._closed = False

    def info(self, message: 'str'):
        if self._closed:
            return
        with self._lock:
            self._handle.write(message + '\n')
            self._handle.flush()
            # CP866-безопасность (R12): stdout реконфигурирован в cp866 в main();
            # предзащита на случай нестандартного окружения
            print(message.encode('cp866', 'replace').decode('cp866'), flush=True)

    def close(self):
        with self._lock:
            if self._closed:
                return
            self._closed = True
            self._handle.close()

# --- Модель игры (R10/R11, data-model.md) ---
TRANSITION_DELAY = 0.4  # TRANSITION_SCAN_DELAY_SECONDS у бота
# Удержание оверлея "All items found!" после удаления последнего предмета
# этапа. Бот проверяет stage_completion_visible только на 3-м подряд пустом
# скане панели (auto.py:180-184: empty_scans % 3 == 0), а между сканами
# проходит полный цикл screencap + OCR (~1.5-2.5 c), поэтому фиксированной
# паузы 3.5 c не хватало: бот успевал 2 пустых скана до смены этапа,
# attempts.clear() (auto.py:195) не происходил, и повторяющийся
# 3-предметный префикс этапов ложно срабатывал "Two taps did not remove"
# (auto.py:217-223) — как на garden-season-5: {ball, balloon, butterfly}
# в префиксах этапов 2, 3 и 5 (прогон bot3, логи стенда).
# Удержание адаптивное: оно заканчивается, когда бот снимает оверлей
# COMPLETION_EMPTY_SCANS раз (т.е. уже успел сделать проверку завершения);
# COMPLETION_HOLD_MAX — страховка от медленного/зависшего бота.
COMPLETION_EMPTY_SCANS = 3
COMPLETION_HOLD_MAX = 15.0
HIT_HALF = (56 / 2.0) * 1.1  # спрайт 56 px + 10% припуска (R9)


class StageItem:
    __slots__ = ('name', 'x_pct', 'y_pct', 'removed')

    def __init__(self, name: 'str', x_pct: 'float', y_pct: 'float'):
        self.name = name
        self.x_pct = x_pct
        self.y_pct = y_pct
        self.removed = False


class EventState:
    '''Модель события: этапы, удаления, переходы. Свежее состояние на запуск (R11).

    LISTENING (до первого screencap) -> ARMED (до первого удаления)
    -> RUNNING -> COMPLETED (все этапы) -> STOPPED (выход).

    После удаления последнего предмета этапа stand держит «экран
    завершения» (пустая панель целей + оверлей "All items found!"), пока
    бот не снимет его COMPLETION_EMPTY_SCANS раз (именно на 3-м пустом
    скане бот проверяет stage_completion_visible и сбрасывает attempts,
    auto.py:172-206), с пределом COMPLETION_HOLD_MAX.
    '''

    def __init__(self, scene: 'SceneData', renderer: 'Renderer', log: 'SessionLog', ghost: 'str | None' = None):
        self.scene = scene
        self.renderer = renderer
        self.log = log
        self.ghost = normalise(ghost) if ghost else None
        self.stages = [frozenset(stage) for stage in scene.stages]
        if not self.stages:  # например greenhouse: 0 стадий, но есть предметы
            self.stages = [frozenset(scene.items)]
        self.stage_index = 0
        self.state = 'LISTENING'
        self.stage_items: 'list[StageItem]' = []
        self._transition_at: 'float | None' = None
        self._hold_captures = 0
        self._ghost_position: 'tuple[float, float] | None' = None
        self._once_callback = None
        self._render_key: 'tuple | None' = None
        self._last_png: 'bytes | None' = None
        self._lock = threading.RLock()
        if self.ghost:
            self._ghost_position = self._pick_ghost_position(self._stage_items_plain(0))
            self.log.info(f'ghost: dev-предмет {self.ghost!r} на позиции '
                          f'({self._ghost_position[0]:.1f}, {self._ghost_position[1]:.1f}) %')
        self._load_stage(0)

    def _stage_names(self, index: 'int') -> 'list[str]':
        return sorted(self.stages[index], key=lambda name: (normalise(name), name))

    def _stage_items_plain(self, index: 'int') -> 'list[StageItem]':
        items = []
        grid_free = 0
        for name in self._stage_names(index):
            found = self.scene.position(name)
            if found is None:
                found = grid_position(grid_free)
                grid_free += 1
            items.append(StageItem(name, found[0], found[1]))
        return items

    def _pick_ghost_position(self, items: 'list[StageItem]') -> 'tuple[float, float]':
        '''Сеточный слот, максимально удалённый от реальных предметов 1-го этапа:
        hit-test (R9) тапа обучения должен однозначно попадать в ghost.'''

        best = grid_position(0)
        best_score = -1.0
        for index in range(21):
            candidate = grid_position(index)
            cx, cy = item_screen_center(*candidate)
            score = 1e18
            for other in items:
                ox, oy = item_screen_center(other.x_pct, other.y_pct)
                score = min(score, (cx - ox) ** 2 + (cy - oy) ** 2)
            if score > best_score:
                best, best_score = candidate, score
        return best

    def _load_stage(self, index: 'int'):
        self.stage_index = index
        items = self._stage_items_plain(index)
        if self.ghost:
            items.insert(0, StageItem(self.ghost, *self._ghost_position))
        self.stage_items = items
        self._transition_at = None
        self._hold_captures = 0
        if not items:  # пустой этап - сразу переход
            self._transition_at = time.monotonic() + TRANSITION_DELAY

    def _advance_if_due(self):
        '''Вызывать под _lock: переход этапа/COMPLETED по таймеру:
        TRANSITION_DELAY (пустой этап) или удержание оверлея завершения
        (COMPLETION_HOLD_MAX либо COMPLETION_EMPTY_SCANS сканов бота).'''

        if self.state == 'COMPLETED' or self._transition_at is None:
            return
        if time.monotonic() < self._transition_at:
            return
        self._transition_at = None
        if self.stage_index + 1 < len(self.stages):
            self._load_stage(self.stage_index + 1)
            self.log.info(f'этап: {self.stage_index + 1} из {len(self.stages)} '
                          f'({len(self.stage_items)} предметов)')
        else:
            self.state = 'COMPLETED'
            self.log.info('состояние: COMPLETED (все этапы завершены)')
            if self._once_callback is not None:
                self._once_callback()

    def _note_bot_capture(self):
        '''Скриншот бота (ADB screencap) во время удержания оверлея
        завершения. Как только бот снял оверлей COMPLETION_EMPTY_SCANS раз,
        удержание заканчивается: именно на 3-м пустом скане бот проверяет
        stage_completion_visible (auto.py:180-184), поэтому оверлей обязан
        дожить до этого кадра. Перенос перехода на следующий запрос —
        «считывающий» кадр должен ещё показать оверлей; следующий кадр
        бот получит уже со следующего этапа.'''

        if self.state == 'COMPLETED' or self._transition_at is None:
            return
        if not (bool(self.stage_items) and all(item.removed for item in self.stage_items)):
            return
        self._hold_captures += 1
        if self._hold_captures >= COMPLETION_EMPTY_SCANS:
            self.log.info(f'оверлей завершения: {self._hold_captures} сканов бота, '
                          f'переход по следующему запросу')
            self._transition_at = time.monotonic()

    def _show_completion(self) -> 'bool':
        '''Оверлей "All items found!": при COMPLETED или пока этап полностью
        убран и идёт удержание оверлея завершения — боту нужны пустая панель
        целей и фраза для stage_completion_visible (auto.py:172-206).'''

        if self.state == 'COMPLETED':
            return True
        return (self._transition_at is not None and bool(self.stage_items)
                and all(item.removed for item in self.stage_items))

    def _snapshot_key(self) -> 'tuple':
        return (self.state, self.stage_index,
                tuple(item.removed for item in self.stage_items))

    def snapshot_key(self) -> 'tuple':
        with self._lock:
            self._advance_if_due()
            return self._snapshot_key()

    def screenshot(self, count_capture: 'bool' = False) -> 'bytes':
        '''PNG текущей сцены (R7/R8): рендер только при смене состояния —
        PNG детерминирован по состоянию, байты идентичны при повторных запросах.

        count_capture=True — запрос от бота (ADB screencap): во время
        удержания оверлея завершения такие запросы приближают переход
        (_note_bot_capture). GUI-окно поллит без подсчёта.'''

        with self._lock:
            self._advance_if_due()
            if count_capture:
                self._note_bot_capture()
            if self.state == 'LISTENING':
                self.state = 'ARMED'
                self.log.info('состояние: LISTENING -> ARMED (первый screencap)')
            key = self._snapshot_key()
            if key != self._render_key or self._last_png is None:
                self._last_png = self.renderer.render(self.stage_items, self.stage_index,
                                                      len(self.stages),
                                                      self._show_completion())
                self._render_key = key
            return self._last_png

    def handle_tap(self, x: 'float', y: 'float') -> 'tuple[str | None, str]':
        '''Hit-test тапа в пикселях скриншота (R9): (имя предмета | None, hit/miss).'''

        with self._lock:
            self._advance_if_due()
            if self.state == 'COMPLETED':
                return None, 'miss (сцена завершена)'
            best_name, best_dist = None, None
            for item in self.stage_items:
                if item.removed:
                    continue
                cx, cy = item_screen_center(item.x_pct, item.y_pct)
                if abs(x - cx) > HIT_HALF or abs(y - cy) > HIT_HALF:
                    continue
                dist = (x - cx) ** 2 + (y - cy) ** 2
                if best_dist is None or dist < best_dist:
                    best_name, best_dist = item.name, dist
            if best_name is None:
                return None, 'miss'
            for item in self.stage_items:
                if item.name == best_name:
                    item.removed = True
                    break
            remaining = sum(1 for item in self.stage_items if not item.removed)
            if self.state == 'ARMED':
                self.state = 'RUNNING'
                self.log.info('состояние: ARMED -> RUNNING (первое удаление)')
            if remaining == 0:
                self._hold_captures = 0
                self._transition_at = time.monotonic() + COMPLETION_HOLD_MAX
                self.log.info(f'этап {self.stage_index + 1} завершён: все предметы '
                              f'найдены (оверлей: {COMPLETION_EMPTY_SCANS} сканов бота, '
                              f'макс. {COMPLETION_HOLD_MAX:.0f} c)')
            return best_name, 'hit'

    def describe(self) -> 'str':
        with self._lock:
            removed = sum(1 for item in self.stage_items if item.removed)
            return (f'карта {self.scene.id}, этап {self.stage_index + 1}/{len(self.stages)}, '
                    f'убрано {removed}/{len(self.stage_items)}, состояние {self.state}')

# --- ADB device-side (contracts/adb-device.md) ---


class _Stream:
    __slots__ = ('host_id', 'local_id', 'done')

    def __init__(self, host_id: 'int', local_id: 'int'):
        self.host_id = host_id
        self.local_id = local_id
        self.done = False


class AdbConnection:
    '''Одна adb-сессия: CNXN-рукопожатие, стримы, OKAY-пейсинг (§1-§4).'''

    def __init__(self, sock: 'socket.socket', state: 'EventState', log: 'SessionLog',
                 on_handshake: 'Callable[[AdbConnection], None] | None' = None):
        self.sock = sock
        self.state = state
        self.log = log
        self._streams: 'dict[int, _Stream]' = {}
        self._next_id = 1
        self._on_handshake = on_handshake

    def run(self) -> 'None':
        try:
            self.sock.settimeout(15.0)
            frame = self._recv_frame()
            if frame is None or frame.command != A_CNXN:
                name = 'нет ответа' if frame is None else f'0x{frame.command:08x}'
                self.log.info(f'adb: рукопожатие: ждали CNXN, получили {name}; закрываем')
                return
            self.log.info('adb: рукопожатие CNXN получено, отвечаем баннером')
            self._send(A_CNXN, A_VERSION, 0x00100000, DEVICE_BANNER)
            if self._on_handshake is not None:
                self._on_handshake(self)
            while True:
                self.sock.settimeout(IDLE_TIMEOUT)
                self._dispatch(self._recv_frame())
        except (OSError, AdbProtocolError) as exc:
            self.log.info(f'adb: соединение закрыто ({type(exc).__name__})')
        finally:
            self.stop()

    def stop(self) -> 'None':
        try:
            self.sock.close()
        except OSError:
            pass

    # --- кадры ---

    def _recv_exact(self, count: 'int') -> 'bytes':
        buffer = b''
        while len(buffer) < count:
            chunk = self.sock.recv(count - len(buffer))
            if not chunk:
                raise AdbProtocolError('socket closed')
            buffer += chunk
        return buffer

    def _recv_frame(self) -> 'Frame':
        command, arg0, arg1, data_length, _check, _magic = decode_header(self._recv_exact(24))
        payload = self._recv_exact(data_length) if data_length else b''
        return Frame(command, arg0, arg1, payload)

    def _send(self, command: 'int', arg0: 'int', arg1: 'int', payload: 'bytes' = b''):
        self.sock.sendall(encode_frame(command, arg0, arg1, payload))

    # --- события ---

    def _dispatch(self, frame: 'Frame'):
        command = frame.command
        if command == A_OPEN:
            self._handle_open(frame)
        elif command == A_WRTE:
            # данные хоста (shell-v2 extended и т.п.): подтверждаем, игнорируем
            self._send(A_OKAY, frame.arg1, frame.arg0)
            self.log.info(f'adb: WRTE от хоста ({len(frame.payload)} байт), проигнорировано')
        elif command == A_CLSE:
            self._close_stream(frame.arg0, frame.arg1)
            self.log.info(f'adb: CLSE от хоста (arg0={frame.arg0}, arg1={frame.arg1})')
        elif command == A_OKAY:
            self.log.info(f'adb: поздний OKAY (arg0={frame.arg0}, arg1={frame.arg1})')
        elif command == A_PING:
            self._send(A_PONG, frame.arg0, frame.arg1)
            self.log.info('adb: PING -> PONG')
        elif command == A_CNXN:
            self._send(A_CNXN, A_VERSION, 0x00100000, DEVICE_BANNER)
            self.log.info('adb: повторный CNXN по соединению, отвечаем баннером')
        else:
            self.log.info(f'adb: неизвестная команда 0x{command:08x}, игнорируем')

    def _handle_open(self, frame: 'Frame'):
        # строка сервиса нуль-терминируется по aprotocol
        service = frame.payload.decode('utf-8', 'replace').rstrip('\x00')
        stream = _Stream(frame.arg0, self._next_id)
        self._next_id += 1
        self._streams[stream.local_id] = stream
        self.log.info(f'adb: OPEN service={service!r} (their={stream.host_id}, our={stream.local_id})')
        self._send(A_OKAY, stream.local_id, stream.host_id)
        if service.startswith('exec:'):
            if 'screencap' in service:
                started = time.perf_counter()
                png = self.state.screenshot(count_capture=True)
                self.log.info(f'screencap: {self.state.describe()}, {len(png)} байт, '
                              f'рендер {time.perf_counter() - started:.2f} c')
                if self._send_stream_data(stream, png):
                    self._send_clse(stream)
            else:
                self.log.info('adb: неизвестный exec: сервис, CLSE')
                self._send_clse(stream)
        elif service.startswith('shell,v2,') or service.startswith('shell:'):
            command = service.rsplit(':', 1)[-1]
            self._handle_shell(stream, command)
        else:
            self.log.info('adb: неизвестный сервис, CLSE')
            self._send_clse(stream)

    def _handle_shell(self, stream: '_Stream', command: 'str'):
        '''shell-v2: пустой stdout + exit 0 + CLSE (rc=0); input tap -> hit-test (R9).'''

        match = re.fullmatch(r'input tap (\d+) (\d+)', command.strip())
        if match:
            x, y = int(match.group(1)), int(match.group(2))
            name, detail = self.state.handle_tap(x, y)
            self.log.info(f'tap: input tap {x} {y} -> {detail}' + (f' ({name})' if name else ''))
        else:
            self.log.info(f'shell: {command!r} -> пустой stdout, exit 0')
        # shell-v2 (R5): [1B id][4B LE len][data]; exit = id 3, len=4, u32 LE код.
        # Два отдельных WRTE (stdout, exit) — как на реальном adbd.
        # ВАЖНО: len идёт ДО data: exit-фрейм кода 0 = 03 | 04 00 00 00 | 00 00 00 00
        # (проверено MITM-захватом против mini_adbd с rc=0, 2026-12-19).
        stdout_frame = b'\x01\x00\x00\x00\x00'
        exit_frame = b'\x03\x04\x00\x00\x00\x00\x00\x00\x00'
        if self._send_stream_data(stream, stdout_frame) and \
           self._send_stream_data(stream, exit_frame):
            self._send_clse(stream)

    # --- потоки данных и flow control ---

    def _send_stream_data(self, stream: '_Stream', data: 'bytes') -> 'bool':
        offset = 0
        total = len(data)
        while offset < total:
            chunk = data[offset:offset + CHUNK_SIZE]
            self._send(A_WRTE, stream.local_id, stream.host_id, chunk)
            offset += len(chunk)
            if not self._wait_okay(stream, WRTE_ACK_TIMEOUT):
                self.log.info('adb: нет OKAY на WRTE за 15 c, рвём стрим')
                self._send_clse(stream)
                return False
        return True

    def _wait_okay(self, stream: '_Stream', timeout: 'float') -> 'bool':
        deadline = time.monotonic() + timeout
        while not stream.done:
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                return False
            self.sock.settimeout(remaining)
            try:
                frame = self._recv_frame()
            except socket.timeout:
                return False
            except (OSError, AdbProtocolError):
                return False
            if frame.command == A_OKAY and frame.arg0 == stream.host_id and frame.arg1 == stream.local_id:
                return True
            if frame.command == A_CLSE:
                self._close_stream(frame.arg0, frame.arg1)
                continue
            if frame.command == A_PING:
                self._send(A_PONG, frame.arg0, frame.arg1)
                continue
            if frame.command == A_OPEN:
                self._handle_open(frame)
                continue
            if frame.command == A_WRTE:
                # WRTE хоста (stdin-EOF 04 00 00 00 00) приходит в этом окне —
                # по протоколу каждый WRTE ACK-ится OKAY (как в _dispatch;
                # на реальном adbd видно в захвате _mitm_real.log).
                self._send(A_OKAY, frame.arg1, frame.arg0)
                self.log.info(f'adb: WRTE от хоста в ожидании OKAY '
                              f'({len(frame.payload)} байт), подтверждено')
                continue
            self.log.info(f'adb: неожиданный кадр 0x{frame.command:08x} в ожидании OKAY')
        return False

    def _close_stream(self, host_id: 'int', local_id: 'int'):
        for candidate in self._streams.values():
            if candidate.host_id == host_id or candidate.local_id == local_id:
                candidate.done = True
                return

    def _send_clse(self, stream: '_Stream'):
        if stream.done:
            return
        stream.done = True
        self._send(A_CLSE, stream.local_id, stream.host_id)

class AdbServer:
    '''TCP-слушатель 127.0.0.1:<port>; одна активная adb-сессия (§1: новое
    adb-соединение с CNXN закрывает старое; соединение без рукопожатия —
    мусор, закрывается само и активную сессию не трогает).'''

    def __init__(self, port: 'int', state: 'EventState', log: 'SessionLog'):
        self.port = port
        self.state = state
        self.log = log
        self.stop_event = threading.Event()
        self._listener: 'socket.socket | None' = None
        self._connection: 'AdbConnection | None' = None
        self._claim_lock = threading.Lock()
        self._winddown = threading.Event()
        self._thread = threading.Thread(target=self._accept_loop, name='event-adb', daemon=True)

    def start(self) -> 'None':
        # БЕЗ SO_REUSEADDR: на Windows он разрешает двойной bind на занятый
        # порт, и соединения молча уходят старому слушателю (ловушка).
        listener = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        listener.bind(('127.0.0.1', self.port))
        listener.listen(4)
        listener.settimeout(1.0)
        self._listener = listener
        self._thread.start()
        self.log.info(f'слушаю 127.0.0.1:{self.port}, serial 127.0.0.1:{self.port}')

    def _accept_loop(self):
        while not self.stop_event.is_set():
            try:
                conn, addr = self._listener.accept()
            except socket.timeout:
                continue
            except OSError:
                break
            self.log.info(f'adb: новое соединение от {addr[0]}:{addr[1]}')
            connection = AdbConnection(conn, self.state, self.log,
                                       on_handshake=self._claim)
            # сессия в отдельном потоке: зависший recv мёртвого хоста не должен
            # блокировать accept (сервер adb повторяет соединение). Старую
            # сессию закрываем только в _claim (после CNXN), иначе порт-проба
            # (смоук wait_for_port, сканер) роняла бы активный adb-транспорт.
            threading.Thread(target=self._run_session, args=(connection,),
                             name=f'event-adb-{addr[1]}', daemon=True).start()
            if self._winddown.is_set():
                self.stop()

    def _claim(self, connection: 'AdbConnection') -> 'None':
        '''Новая adb-сессия (CNXN получен) занимает место: старая закрывается
        (§1). Вызывается из потока сессии; мусорные соединения сюда не
        доходят (run() их закрывает до колбэка).'''

        with self._claim_lock:
            previous = self._connection
            if previous is not None and previous is not connection:
                self.log.info('adb: новое adb-соединение (CNXN) закрывает старое')
                previous.stop()
            self._connection = connection

    def _run_session(self, connection: 'AdbConnection') -> 'None':
        connection.run()
        with self._claim_lock:
            if self._connection is connection:
                self._connection = None

    def begin_once_winddown(self, grace: 'float') -> 'None':
        '''--once после COMPLETED: не принимать новых, уйти через grace секунд
        (бот должен успеть прочитать completion-экран).'''

        self._winddown.set()
        self.log.info(f'--once: завершение через {grace:.0f} c после COMPLETED')
        if self._listener is not None:
            try:
                self._listener.close()
            except OSError:
                pass
        threading.Thread(target=lambda: (time.sleep(grace), self.stop()),
                         name='event-once', daemon=True).start()

    def stop(self) -> 'None':
        self.stop_event.set()
        if self._listener is not None:
            try:
                self._listener.close()
            except OSError:
                pass
        with self._claim_lock:
            current = self._connection
            self._connection = None
        if current is not None:
            current.stop()

    def wait(self) -> 'None':
        self._thread.join()
        connection = self._connection
        if connection is not None:
            connection.stop()

# --- CLI и точка входа (contracts/cli.md) ---

ONCE_GRACE_SECONDS = 15.0


def resolve_map(maps: 'list[SceneData]', hint: 'str') -> 'SceneData':
    '''Семантика как у --map бота: solo-номер, точное id/имя, префикс/фрагмент имени.'''

    wanted = normalise(hint)
    solo = [scene for scene in maps if not scene.coop]
    if wanted.isdigit():
        number = int(wanted)
        if 1 <= number <= len(solo):
            return solo[number - 1]
    exact = [scene for scene in maps
             if wanted in (normalise(scene.id), normalise(scene.name))]
    if len(exact) == 1:
        return exact[0]
    prefix = [scene for scene in maps
              if wanted and normalise(scene.name).startswith(wanted)]
    if len(prefix) == 1:
        return prefix[0]
    partial = [scene for scene in maps if wanted and wanted in normalise(scene.name)]
    if len(partial) == 1:
        return partial[0]
    raise LookupError(f'карта {hint!r} не найдена или неоднозначна '
                      f'(допустимы: id, имя, фрагмент имени, номер solo)')


def build_arg_parser() -> 'argparse.ArgumentParser':
    parser = argparse.ArgumentParser(
        description='Стенд-эмулятор события Dreamscape: фиктивное ADB-устройство '
                    'для прогона неизменённого бота (src/dreamscape_bot).')
    parser.add_argument('--map', required=True,
                        help='карта: id (напр. market), имя/фрагмент или номер solo, как у --map бота')
    parser.add_argument('--port', type=int, default=5553,
                        help='TCP-порт на 127.0.0.1 (def 5553)')
    parser.add_argument('--lang', choices=('ru', 'en'), default='ru',
                        help='язык подписок сцены: ru (def; dreamscape_ru_names.txt) или en')
    parser.add_argument('--once', action='store_true',
                        help='выйти (rc=0) после завершения всех этапов')
    parser.add_argument('--no-window', action='store_true',
                        help='не открывать окно сцены стенда (headless-прогон)')
    parser.add_argument('--ghost', metavar='LABEL', default=None,
                        help='dev-флаг для прогона обучения (US3): неизвестный предмет LABEL '
                             'первым на этапах; бот откроет пикер и сохранит координату')
    return parser


def register_with_adb_server(log: 'SessionLog', port: 'int') -> 'None':
    '''Best-effort `adb connect 127.0.0.1:<port>` после bind+listen:
    TCP-устройство появляется в `adb devices` (и в списках бота/GUI)
    только после коннекта, а `make event` не может сделать это сама —
    цель держит стенд в переднем плане ради Ctrl+C.

    Перед коннектом — `adb disconnect` того же seriala (best-effort):
    после остановки стенда adb-сервер держит транспорт как `offline`,
    и `adb connect` отвечает "already connected", не перезванивая —
    устройство зависло бы offline (проверено прогоном 2026-12-20).

    Не останавливает стенд при неудаче: adb.exe может отсутствовать
    (автономный запуск стенда) или сервер — занят. Ручной вариант:
    `make adb-connect PORT=<port>` (то же после перезапуска adb-сервера).'''

    adb = ROOT / 'adb.exe'
    if not adb.is_file():
        log.info(f'adb: {adb.name} не найден в корне репо, авто-коннект '
                 f'пропущен (вручную: make adb-connect PORT={port})')
        return
    flags = 0x08000000 if os.name == 'nt' else 0
    try:
        subprocess.run([str(adb), 'disconnect', f'127.0.0.1:{port}'],
                       capture_output=True, text=True, timeout=15,
                       creationflags=flags)
    except (OSError, subprocess.TimeoutExpired):
        pass  # serial не зарегистрирован — нормально
    try:
        result = subprocess.run(
            [str(adb), 'connect', f'127.0.0.1:{port}'],
            capture_output=True, text=True, timeout=15,
            creationflags=flags)
        lines = (result.stdout or '').strip().splitlines()
        detail = lines[0] if lines else f'rc={result.returncode}'
        log.info(f'adb connect 127.0.0.1:{port}: {detail}')
    except (OSError, subprocess.TimeoutExpired) as exc:
        log.info(f'adb connect 127.0.0.1:{port}: ошибка ({exc}); '
                 f'вручную: make adb-connect PORT={port}')


def main(argv: 'list[str] | None' = None) -> 'int':
    # CP866-консоль (R12): независимо от текущей кодовой страницы
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding='cp866', errors='replace')
        except (OSError, ValueError, AttributeError):
            pass
    args = build_arg_parser().parse_args(argv)
    # 1. загрузка данных (read-only, FR-005)
    try:
        maps = load_maps(ROOT / 'dreamscape_maps',
                         load_learned(ROOT / 'dreamscape-learned.json'),
                         load_coord_overrides(ROOT / 'src' / 'dreamscape_bot' / 'maps.py'))
    except (OSError, ValueError) as exc:
        print(f'ошибка: не удалось загрузить данные карт: {exc}')
        return 1
    if not maps:
        print('ошибка: dreamscape_maps/index.json пуст или не читается')
        return 1
    try:
        scene = resolve_map(maps, args.map)
    except LookupError as exc:
        print(f'ошибка: {exc}')
        return 1
    log = SessionLog(ROOT / 'logs')
    log.info(f'Эмулятор события: карта {scene.id} ({scene.name}), порт {args.port}, '
             f'serial 127.0.0.1:{args.port}, язык {args.lang}')
    if args.ghost:
        log.info(f'--ghost {args.ghost!r}: dev-режим прогона обучения (US3)')
    # FR-010: русские подписки (только чтение dreamscape_ru_names.txt, FR-005);
    # бот матчит их через RU_NAMES в индексе match_targets.
    ru_names = load_ru_names(ROOT / 'dreamscape_ru_names.txt')
    if args.lang == 'ru':
        log.info(f'переводы загружены: {len(ru_names)} имён из dreamscape_ru_names.txt')
    renderer = Renderer(scene, ROOT, lang=args.lang, ru_names=ru_names)
    state = EventState(scene, renderer, log, ghost=args.ghost)
    # 2. bind + listen
    server = AdbServer(args.port, state, log)
    try:
        server.start()
    except OSError as exc:
        log.info(f'ошибка: не удалось занять 127.0.0.1:{args.port} ({exc}); порт занят?')
        log.close()
        return 1
    if args.once:
        state._once_callback = lambda: server.begin_once_winddown(ONCE_GRACE_SECONDS)
    # 2b. авто-регистрация в adb-сервере (best-effort, см. register_with_adb_server)
    register_with_adb_server(log, args.port)
    # 3. окно сцены (FR-008; вспомогательный компонент)
    window = None
    if not args.no_window:
        try:
            from event_window import SceneWindow
            window = SceneWindow(scene, state, server.stop_event)
        except Exception as exc:
            log.info(f'окно: не удалось открыть ({exc}); работа без окна')
            window = None
    stop_event = server.stop_event
    try:
        if window is not None:
            window.mainloop()  # tkinter на основном потоке; закрытие окна != стоп
            if not stop_event.is_set():
                log.info('окно закрыто, событие продолжается без окна')
        stop_event.wait()
    except KeyboardInterrupt:
        log.info('Ctrl+C: остановка')
    finally:
        server.stop()
        server.wait()
        if window is not None:
            window.close()
        log.info(f'остановлено: {state.describe()}')
        log.close()
    return 0


if __name__ == '__main__':
    sys.exit(main())
