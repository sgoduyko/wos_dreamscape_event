'''Dreamscape — window application for the Whiteout Survival Dreamscape bot.

No console needed: choose BlueStacks, press Start, open a stage in the game.
The bot recognises the map by its picture, reads Russian labels and taps.
'''

from __future__ import annotations
import json
import os
import queue
import re
import subprocess
import sys
import threading
import time
import traceback
from datetime import datetime
from pathlib import Path
import tkinter as tk
from tkinter import messagebox, ttk
if sys.stdout is None:
    sys.stdout = open(os.devnull, 'w', encoding='utf-8')
if sys.stderr is None:
    sys.stderr = open(os.devnull, 'w', encoding='utf-8')
APP_TITLE = 'Dreamscape бот'

def app_dir() -> 'Path':
    if getattr(sys, 'frozen', False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent

BASE = app_dir()
os.chdir(BASE)
if str(BASE) not in sys.path:
    sys.path.insert(0, str(BASE))
try:
    import dreamscape_bot as bot
except Exception as exc:
    # A broken/missing cards/ raises DreamscapeError while the package init is
    # still running (the class name is not bound yet) — catch by name.
    if type(exc).__name__ == 'DreamscapeError':
        messagebox.showerror(APP_TITLE, 'Не удалось загрузить данные карт (cards/):\n\n' + str(exc))
        raise SystemExit(1)
    raise
import logging

def _quiet_rapidocr():
    for name in list(logging.root.manager.loggerDict):
        if 'rapidocr' in name.casefold():
            logger = logging.getLogger(name)
            logger.setLevel(logging.ERROR)
            for handler in logger.handlers:
                if not isinstance(handler, logging.StreamHandler):
                    continue
                handler.setStream(sys.__stderr__ or open(os.devnull, 'w'))
    logging.raiseExceptions = False

_quiet_rapidocr()
SETTINGS_FILE = BASE / 'dreamscape_settings.json'
PROFILES_FILE = BASE / 'dreamscape_profiles.json'
CREATE_NO_WINDOW = 134217728 if os.name == 'nt' else 0

def run_quiet(command: 'list[str]', timeout: 'float'=5.0):
    try:
        return subprocess.run(command, capture_output=True, text=True, timeout=timeout, creationflags=CREATE_NO_WINDOW)
    except (OSError, subprocess.TimeoutExpired):
        return

def _patch_bot_subprocess():
    '''Hide the console window of every adb call made by the bot.'''

    original = bot.subprocess.run
    def run(*args, **kwargs):
        kwargs.setdefault('creationflags', CREATE_NO_WINDOW)
        return original(*args, **kwargs)

    bot.subprocess.run = run

def tcp_open(port: 'int') -> 'bool':
    import socket
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    sock.settimeout(0.05)
    try:
        return sock.connect_ex(('127.0.0.1', port)) == 0
    except OSError:
        return False
    finally:
        sock.close()

def bluestacks_ports() -> 'list[int]':
    ports = []
    for conf in Path('C:\\ProgramData\\BlueStacks_nxt\\bluestacks.conf'), Path('C:\\ProgramData\\BlueStacks_nxt_cn\\bluestacks.conf'):
        try:
            text = conf.read_text(encoding='utf-8', errors='ignore')
        except OSError:
            continue
        for value in re.findall('adb_port="(\\d+)"', text):
            if int(value) and int(value) not in ports:
                ports.append(int(value))
    for port in range(5555, 5636, 10):
        if port not in ports:
            ports.append(port)
    return ports

def load_profiles() -> 'dict[str, str]':
    try:
        data = json.loads(PROFILES_FILE.read_text(encoding='utf-8'))
        return {k.casefold(): v for k, v in data.items() if isinstance(v, str)}
    except (OSError, ValueError, AttributeError):
        return {}

def save_profiles(profiles: 'dict[str, str]') -> 'None':
    try:
        PROFILES_FILE.write_text(json.dumps(profiles, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    except OSError:
        pass

def find_instances(adb: 'str', deep: 'bool'=False) -> 'list[tuple[str, str, str]]':
    '''Return [(serial, android_id, display name)].'''

    run_quiet([adb, 'start-server'], timeout=10)
    ports = bluestacks_ports()
    if deep:
        ports += [port for port in range(49152, 65536) if port not in ports]
    open_ports = [port for port in ports if tcp_open(port)] if not deep else _scan(ports)
    for port in open_ports:
        run_quiet([adb, 'connect', f'127.0.0.1:{port}'], timeout=3)
    result = run_quiet([adb, 'devices'], timeout=5)
    found = []
    profiles = load_profiles()
    seen_ids = set()
    if result is None:
        return found
    lines = result.stdout.splitlines()[1:]
    lines.sort(key=(lambda line: 0 if line.startswith('127.0.0.1:') else 1))
    for line in lines:
        parts = line.split()
        if not len(parts) < 2:
            if parts[1] != 'device':
                continue
            serial = parts[0]
            id_result = run_quiet([adb, '-s', serial, 'shell', 'settings', 'get', 'secure', 'android_id'], 4)
            android_id = id_result.stdout.strip().casefold() if id_result and id_result.returncode == 0 else ''
            if android_id in seen_ids and android_id:
                continue
            seen_ids.add(android_id)
            name = profiles.get(android_id) or f'BlueStacks {android_id[-6:] or serial}'
            profiles.setdefault(android_id, name) if android_id else None
            found.append((serial, android_id, name))
        continue
    save_profiles(profiles)
    return found

def _scan(ports: 'list[int]') -> 'list[int]':
    import concurrent.futures
    with concurrent.futures.ThreadPoolExecutor(max_workers=256) as pool:
        flags = list(pool.map(tcp_open, ports))
    return [port for port, ok in zip(ports, flags) if ok]

class Worker:
    def __init__(self, app, serial: 'str', android_id: 'str', name: 'str'):
        self.app = app
        self.serial = serial
        self.tag = android_id or serial.replace(':', '-')
        self.name = name
        self.stop_event = threading.Event()
        self.learn_request = threading.Event()
        self.thread = None
        self.log_file = None
        self.state = 'запуск'
        self.map_name = '—'
        self.stages = 0
        self.rounds = 0

    def alive(self) -> 'bool':
        return bool(self.thread and self.thread.is_alive())


_THREAD_WORKERS: dict[int, Worker] = {}
_SAVE_LOCK = threading.Lock()

def current_worker() -> 'Worker | None':
    return _THREAD_WORKERS.get(threading.get_ident())

class _StopProxy:
    def is_set(self) -> 'bool':
        worker = current_worker()
        return bool(worker and worker.stop_event.is_set())


class ThreadRouter:
    '''sys.stdout replacement: each line goes to the log of its emulator.'''

    def __init__(self, sink: 'queue.Queue'):
        self.sink = sink
        self.buffers = {}

    def write(self, text: 'str'):
        ident = threading.get_ident()
        buffer = self.buffers.get(ident, '') + text
        while '\n' in buffer:
            line, buffer = buffer.split('\n', 1)
            worker = _THREAD_WORKERS.get(ident)
            if worker and worker.log_file:
                try:
                    worker.log_file.write(line + '\n')
                    worker.log_file.flush()
                except (OSError, ValueError):
                    pass
            self.sink.put(('log', (worker, line)))
        self.buffers[ident] = buffer

    def flush(self):
        pass


def _install_bot_hooks(app):
    bot.STOP_EVENT = _StopProxy()
    bot.POINT_PICKER = lambda scene, item: app.ask_gui(current_worker(), 'pick_point', scene, item)
    bot.SCENE_PICKER = lambda *args: app.ask_gui(current_worker(), 'pick_scene', *args)
    def manual(labels):
        worker = current_worker()
        if worker is None or not worker.learn_request.is_set():
            return None
        worker.learn_request.clear()
        if not labels:
            print('Подписи сейчас не видны — откройте этап и нажмите кнопку ещё раз.')
            return
        return app.ask_gui(worker, 'pick_label', labels)

    bot.MANUAL_LEARN = manual
    original_save = bot.save_learned_coordinate
    original_ref = bot.save_scene_ref
    def locked_save(*args, **kwargs):
        with _SAVE_LOCK:
            return original_save(*args, **kwargs)

    def locked_ref(*args, **kwargs):
        with _SAVE_LOCK:
            return original_ref(*args, **kwargs)

    bot.save_learned_coordinate = locked_save
    bot.save_scene_ref = locked_ref

class App:
    def __init__(self, root: 'tk.Tk'):
        self.root = root
        self.events = queue.Queue()
        self.instances = []
        self.checks = {}
        self.workers = {}
        self.dialog_open = False
        self.shared_ready = False
        self.settings = self._load_settings()
        root.title(APP_TITLE)
        root.geometry('860x680')
        root.minsize(700, 520)
        self._build()
        sys.stdout = sys.stderr = ThreadRouter(self.events)
        _install_bot_hooks(self)
        root.after(100, self._pump)
        root.after(300, (lambda: self.refresh_instances(deep=False)))
        root.after(1000, self._refresh_table)
        root.protocol('WM_DELETE_WINDOW', self.on_close)

    def _load_settings(self) -> 'dict':
        try:
            return json.loads(SETTINGS_FILE.read_text(encoding='utf-8'))
        except (OSError, ValueError):
            return {}

    def _save_settings(self):
        def num(var, default):
            try:
                return float(var.get())
            except (tk.TclError, ValueError):
                return default

        data = {'lang': self.lang.get(), 'pause_min': num(self.pause_min, 0.5), 'pause_max': num(self.pause_max, 0.9), 'random_pause': self.random_pause.get(), 'unchecked': [aid for aid, var in self.checks.items() if not var.get()]}
        try:
            SETTINGS_FILE.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding='utf-8')
        except OSError:
            pass

    def _build(self):
        style = ttk.Style()
        try:
            style.theme_use('vista')
        except tk.TclError:
            pass
        style.configure('Big.TButton', font=('Segoe UI', 12, 'bold'), padding=8)
        style.configure('Status.TLabel', font=('Segoe UI', 11))
        style.configure('Treeview', rowheight=26, font=('Segoe UI', 10))
        top = ttk.Frame(self.root, padding=10)
        top.pack(fill='x')
        head = ttk.Frame(top)
        head.pack(fill='x')
        ttk.Label(head, text='Эмуляторы BlueStacks (отметьте, на каких работать):', font=('Segoe UI', 10, 'bold')).pack(side='left')
        ttk.Button(head, text='Найти', command=(lambda: self.refresh_instances(deep=True))).pack(side='right')
        self.check_frame = ttk.Frame(top)
        self.check_frame.pack(fill='x', pady=(4, 0))
        opts = ttk.Frame(top)
        opts.pack(fill='x', pady=(8, 0))
        ttk.Label(opts, text='Язык подписей:').pack(side='left')
        self.lang = tk.StringVar(value=self.settings.get('lang', 'ru'))
        ttk.Radiobutton(opts, text='Русский', value='ru', variable=self.lang).pack(side='left', padx=4)
        ttk.Radiobutton(opts, text='English', value='en', variable=self.lang).pack(side='left', padx=4)
        self.random_pause = tk.BooleanVar(value=self.settings.get('random_pause', True))
        self.pause_min = tk.DoubleVar(value=self.settings.get('pause_min', 0.5))
        self.pause_max = tk.DoubleVar(value=self.settings.get('pause_max', 0.9))
        ttk.Checkbutton(opts, text='   Случайная пауза, сек: от', variable=self.random_pause).pack(side='left')
        ttk.Spinbox(opts, from_=0.1, to=5, increment=0.1, width=5, textvariable=self.pause_min).pack(side='left', padx=4)
        ttk.Label(opts, text='до').pack(side='left')
        ttk.Spinbox(opts, from_=0.1, to=5, increment=0.1, width=5, textvariable=self.pause_max).pack(side='left', padx=4)
        buttons = ttk.Frame(self.root, padding=(10, 0))
        buttons.pack(fill='x')
        self.start_button = ttk.Button(buttons, text='▶  Старт', style='Big.TButton', command=self.start)
        self.start_button.pack(side='left')
        self.stop_button = ttk.Button(buttons, text='■  Стоп', style='Big.TButton', command=self.stop, state='disabled')
        self.stop_button.pack(side='left', padx=8)
        self.learn_button = ttk.Button(buttons, text='Показать предмет вручную', command=self.request_learning, state='disabled')
        self.learn_button.pack(side='left', padx=8)
        ttk.Button(buttons, text='Папка', command=(lambda: os.startfile(str(BASE)))).pack(side='right')
        self.status = tk.StringVar(value='Отметьте эмуляторы и нажмите «Старт», затем открывайте этапы в игре.')
        ttk.Label(self.root, textvariable=self.status, style='Status.TLabel', padding=(10, 6)).pack(fill='x')
        table_frame = ttk.Frame(self.root, padding=(10, 0))
        table_frame.pack(fill='x')
        columns = ('name', 'state', 'map', 'stages', 'rounds')
        self.table = ttk.Treeview(table_frame, columns=columns, show='headings', height=4, selectmode='browse')
        for column, title, width in (('name', 'Эмулятор', 200), ('state', 'Состояние', 230), ('map', 'Карта', 200), ('stages', 'Этапов', 70), ('rounds', 'Нажатий', 70)):
            self.table.heading(column, text=title)
            self.table.column(column, width=width, anchor='w')
        self.table.pack(fill='x')
        log_frame = ttk.Frame(self.root, padding=10)
        log_frame.pack(fill='both', expand=True)
        self.log = tk.Text(log_frame, wrap='word', font=('Consolas', 10), bg='#111', fg='#ddd', insertbackground='#ddd', state='disabled')
        scroll = ttk.Scrollbar(log_frame, command=self.log.yview)
        self.log.configure(yscrollcommand=scroll.set)
        self.log.pack(side='left', fill='both', expand=True)
        scroll.pack(side='right', fill='y')
        self.log.tag_configure('ok', foreground='#7ee787')
        self.log.tag_configure('warn', foreground='#f2cc60')
        self.log.tag_configure('err', foreground='#ff7b72')
        self.log.tag_configure('who', foreground='#79c0ff')

    def write_log(self, worker: 'Worker | None', line: 'str'):
        if not line.strip() or '[RapidOCR]' in line or 'text detection result is empty' in line or 'Logging error' in line or "AttributeError: 'NoneType'" in line:
            return None
        tag = ''
        if line.startswith('Карта определена') or 'complete' in line:
            tag = 'ok'
        elif 'Не знаю где' in line or 'Сцена сменилась' in line or 'Two taps' in line:
            tag = 'warn'
        elif 'ОШИБКА' in line or 'Traceback' in line:
            tag = 'err'
        self.log.configure(state='normal')
        if worker is not None:
            self.log.insert('end', f'[{worker.name}] ', 'who')
        self.log.insert('end', line + '\n', tag)
        if int(self.log.index('end-1c').split('.')[0]) > 4000:
            self.log.delete('1.0', '800.0')
        self.log.see('end')
        self.log.configure(state='disabled')
        if worker is not None:
            self._update_worker(worker, line)

    def _update_worker(self, worker: 'Worker', line: 'str'):
        if line.startswith('Карта определена'):
            match = re.search(':\\s(.+?);', line)
            worker.map_name = match.group(1) if match else worker.map_name
            worker.state = 'работает'
        elif line.startswith('Stage') and 'complete' in line:
            worker.stages += 1
            worker.state = 'этап пройден, жду следующий'
        elif line.startswith('Tap round'):
            worker.rounds += 1
            worker.state = 'нажимает'
        elif line.startswith('Жду экран') or line.startswith('Готово.'):
            worker.state = 'жду этап'
        elif line.startswith('Сцена сменилась'):
            worker.state = 'новая сцена'
            worker.map_name = '—'
        elif 'Не знаю где' in line:
            worker.state = 'нужно показать предмет!'
        elif line.startswith('ОШИБКА'):
            worker.state = 'ошибка, повтор'

    def _refresh_table(self):
        for worker in self.workers.values():
            values = worker.name, worker.state if worker.alive() else 'остановлен', worker.map_name, worker.stages, worker.rounds
            if self.table.exists(worker.tag):
                self.table.item(worker.tag, values=values)
            else:
                self.table.insert('', 'end', iid=worker.tag, values=values)
        self.root.after(700, self._refresh_table)

    def refresh_instances(self, deep: 'bool'):
        self.status.set('Ищу BlueStacks…' + (' (полный поиск, до минуты)' if deep else ''))
        def work():
            try:
                found = find_instances(bot.find_adb(BASE), deep=deep)
            except Exception as exc:
                self.events.put(('instances_error', str(exc)))
                return
            self.events.put(('instances', found))

        threading.Thread(target=work, daemon=True).start()

    def _show_instances(self, found):
        self.instances = found
        for child in self.check_frame.winfo_children():
            child.destroy()
        unchecked = set(self.settings.get('unchecked', []))
        old = {aid: var.get() for aid, var in self.checks.items()}
        self.checks = {}
        for serial, android_id, name in found:
            key = android_id or serial
            var = tk.BooleanVar(value=old.get(key, key not in unchecked))
            self.checks[key] = var
            ttk.Checkbutton(self.check_frame, text=f'{name}   ({serial})', variable=var).pack(anchor='w')
        if not found:
            ttk.Label(self.check_frame, foreground='#b00', text='BlueStacks не найден. Запустите его и включите ADB (Настройки → Дополнительно → Android Debug Bridge), затем «Найти».').pack(anchor='w')
            self.status.set('BlueStacks не найден.')
            return
        self.status.set(f'Найдено эмуляторов: {len(found)}. Отметьте нужные и нажмите «Старт».')

    def start(self):
        chosen = [(s, a, n) for s, a, n in self.instances if self.checks.get(a or s, tk.BooleanVar()).get()]
        if not chosen:
            messagebox.showwarning(APP_TITLE, 'Отметьте хотя бы один BlueStacks (кнопка «Найти»).')
            return
        try:
            low, high = sorted((float(self.pause_min.get()), float(self.pause_max.get())))
        except (tk.TclError, ValueError):
            messagebox.showwarning(APP_TITLE, 'Пауза: введите числа через точку, например 0.5 и 0.9.')
            return
        bot.TAP_RANDOM_RANGE = (max(0.1, low), max(0.1, high)) if self.random_pause.get() else None
        self._save_settings()
        if not self.shared_ready:
            self._load_shared_data()
        started = 0
        for serial, android_id, name in chosen:
            key = android_id or serial.replace(':', '-')
            worker = self.workers.get(key)
            if worker:
                if worker.alive():
                    continue
            worker = Worker(self, serial, android_id, name)
            self.workers[key] = worker
            worker.thread = threading.Thread(target=self._run_worker, args=(worker, self.lang.get()), daemon=True)
            worker.thread.start()
            started += 1
        self.stop_button.configure(state='normal')
        self.learn_button.configure(state='normal')
        self.status.set(f'Запущено ботов: {started}. Открывайте этапы в играх — карты определятся сами.')

    def _load_shared_data(self):
        words = bot.load_ru_names(BASE / bot.RU_NAMES_FILENAME)
        refs = bot.load_scene_refs(bot.CARDS_DIR)
        self.write_log(None, f'Словарь: {words} названий, карт: {len(bot.MAPS)}, картинок сцен: {refs}.')
        if bot.TAP_RANDOM_RANGE:
            self.write_log(None, 'Случайная пауза между нажатиями: %.2f–%.2f сек.' % bot.TAP_RANDOM_RANGE)
        self.shared_ready = True

    def stop(self):
        for worker in self.workers.values():
            worker.stop_event.set()
        self.status.set('Останавливаю…')

    def request_learning(self):
        running = [w for w in self.workers.values() if w.alive()]
        selected = self.table.selection()
        worker = self.workers.get(selected[0]) if selected else None
        if worker is None and len(running) == 1:
            worker = running[0]
        if worker is None or not worker.alive():
            messagebox.showinfo(APP_TITLE, 'Выберите в таблице эмулятор, на котором бот не находит предмет.')
            return
        worker.learn_request.set()
        self.status.set(f'{worker.name}: сейчас откроется снимок — выберите подпись и кликните по предмету.')

    def _run_worker(self, worker: 'Worker', lang: 'str'):
        _THREAD_WORKERS[threading.get_ident()] = worker
        log_dir = BASE / 'logs'
        log_dir.mkdir(exist_ok=True)
        stamp = datetime.now().strftime('%Y-%m-%d_%H-%M-%S')
        worker.log_file = open(log_dir / f'{stamp}_{worker.tag}_app.log', 'w', encoding='utf-8')
        try:
            adb = bot.find_adb(BASE)
            run_quiet([adb, 'connect', worker.serial], timeout=3)
            print(f'Подключён: {worker.serial}. Загружаю распознавание текста…')
            engine = bot.create_ocr_engine(lang)
            _quiet_rapidocr()
            print('Готово. Откройте этап в игре и нажмите старт.')
            work_dir = BASE / 'logs'
            while not worker.stop_event.is_set():
                try:
                    bot.run_auto_mode(adb, worker.serial, engine, work_dir / f'live-{worker.tag}.png', work_dir / f'targets-{worker.tag}.png', work_dir / f'preview-{worker.tag}.png', 0.22, 40, None, False, True, False, bot.CARDS_DIR, True, False)
                except KeyboardInterrupt:
                    break
                except bot.DreamscapeError as exc:
                    print(f'ОШИБКА: {exc}. Повтор через 2 секунды…')
                    worker.stop_event.wait(2.0)
        except Exception:
            print('ОШИБКА:\n' + traceback.format_exc())
        finally:
            print('Остановлен.')
            worker.log_file.close()
            worker.log_file = None
            _THREAD_WORKERS.pop(threading.get_ident(), None)
            self.events.put(('stopped', worker))

    def ask_gui(self, worker: 'Worker | None', kind: 'str', *payload):
        answer = {}
        done = threading.Event()
        self.events.put((kind, (worker, payload, answer, done)))
        while not done.wait(0.2):
            if worker is None:
                continue
            if not worker.stop_event.is_set():
                continue
            return
        return answer.get('value')

    def _dialog_point(self, worker, payload, answer, done):
        scene_bgr, item = payload
        title = f'{worker.name}: {item}' if worker else item
        try:
            answer['value'] = bot.pick_point_tk(scene_bgr, title, master=self.root)
        finally:
            done.set()

    def _dialog_scene(self, worker, payload, answer, done):
        candidates, labels, crop = (list(payload) + [None])[:3]
        import base64
        import cv2
        def photo_of(image_bgr, max_w, max_h, master):
            h, w = image_bgr.shape[:2]
            k = min(max_w / w, max_h / h)
            small = cv2.resize(image_bgr, (max(1, int(w * k)), max(1, int(h * k))), interpolation=cv2.INTER_AREA)
            ok, png = cv2.imencode('.png', small)
            return tk.PhotoImage(master=master, data=base64.b64encode(png.tobytes()).decode('ascii'), format='png')

        clean_labels = [label for label in labels if bot.normalise(label)]
        ranked = []
        for scene in bot.MAPS:
            if scene['coop']:
                continue
            hits = len(bot.match_targets(clean_labels, scene['items'])[0]) if clean_labels and scene['items'] else 0
            has_pic = bool(bot.SCENE_REF_FILES.get(scene['id']))
            ranked.append((-hits, not has_pic, -scene['season'], scene['name'].casefold(), scene, hits))
        ranked.sort(key=(lambda row: row[:4]))
        win = tk.Toplevel(self.root)
        win.title(f'{worker.name if worker else ''}: какая это карта?')
        win.attributes('-topmost', True)
        screen_h = win.winfo_screenheight()
        win.geometry(f'1100x{min(900, screen_h - 80)}+40+20')
        win.photos = []
        left = ttk.Frame(win, padding=8)
        left.pack(side='left', fill='y')
        ttk.Label(left, text='Сейчас на экране:', font=('Segoe UI', 11, 'bold')).pack(anchor='w')
        if crop is not None:
            current = photo_of(crop, 260, min(560, screen_h - 300), win)
            win.photos.append(current)
            tk.Label(left, image=current, bd=2, relief='solid').pack(pady=4)
        if clean_labels:
            ttk.Label(left, text='Подписи: ' + ', '.join(clean_labels), wraplength=260).pack(anchor='w', pady=4)
        ttk.Label(left, text='Нажмите на похожую карту справа.\nЕсли её нет — новая карта:', wraplength=260).pack(anchor='w', pady=(10, 4))
        def choose(scene):
            answer['value'] = scene
            win.destroy()

        def new_map():
            choose(bot.create_custom_map(bot.CARDS_DIR))

        tk.Button(left, text='➕ Это новая карта —\nбот будет учиться', font=('Segoe UI', 11, 'bold'), bg='#ffd84d', relief='raised', padx=8, pady=6, command=new_map).pack(fill='x', pady=4)
        ttk.Button(left, text='Пропустить', command=win.destroy).pack(fill='x', pady=4)
        right = ttk.Frame(win)
        right.pack(side='left', fill='both', expand=True)
        canvas = tk.Canvas(right, highlightthickness=0)
        scroll = ttk.Scrollbar(right, orient='vertical', command=canvas.yview)
        grid = ttk.Frame(canvas)
        grid.bind('<Configure>', (lambda _e: canvas.configure(scrollregion=canvas.bbox('all'))))
        canvas.create_window((0, 0), window=grid, anchor='nw')
        canvas.configure(yscrollcommand=scroll.set)
        canvas.pack(side='left', fill='both', expand=True)
        scroll.pack(side='right', fill='y')
        win.bind_all('<MouseWheel>', (lambda e: canvas.yview_scroll(int(-e.delta / 120), 'units')))
        columns = 5
        for index, (_, _, _, _, scene, hits) in enumerate(ranked):
            card = tk.Frame(grid, bd=2, relief='groove', bg='#fff', cursor='hand2', width=180, height=300)
            card.grid(row=index // columns, column=index % columns, padx=5, pady=5, sticky='n')
            card.grid_propagate(False)
            files = bot.SCENE_REF_FILES.get(scene['id']) or []
            picture = None
            for file in files:
                try:
                    import numpy as np
                    image = cv2.imdecode(np.fromfile(str(file), dtype=np.uint8), cv2.IMREAD_COLOR)
                except Exception:
                    image = None
                if not image is not None:
                    continue
                picture = photo_of(image, 168, 220, win)
                break
            title = bot.scene_label(scene) + (f'\n✔ совпало подписей: {hits}' if hits else '')
            if picture is not None:
                win.photos.append(picture)
                body = tk.Label(card, image=picture, bg='#fff')
            else:
                items = [bot.EN_TO_RU.get(item, item) for item in sorted(scene['items'])][:14]
                body = tk.Label(card, text='Нет картинки.\nПредметы:\n' + ', '.join(items), bg='#f4f4f4', wraplength=165, justify='left', font=('Segoe UI', 8), anchor='nw', width=24, height=14)
            body.pack(padx=4, pady=4)
            caption = tk.Label(card, text=title, bg='#fff', wraplength=170, font=('Segoe UI', 9, 'bold'), fg='#0a7d27' if hits else '#222')
            caption.pack()
            for widget in card, body, caption:
                widget.bind('<Button-1>', (lambda _e, sc=scene: choose(sc)))
            continue
        win.bell()
        win.focus_force()
        self.root.wait_window(win)
        try:
            self.root.unbind_all('<MouseWheel>')
        except tk.TclError:
            pass
        done.set()

    def _dialog_label(self, worker, payload, answer, done):
        (labels,) = payload
        if len(labels) == 1:
            answer['value'] = labels[0]
            done.set()
            return
        win = tk.Toplevel(self.root)
        win.title(f'{worker.name if worker else ''}: какой предмет показать?')
        win.attributes('-topmost', True)
        ttk.Label(win, text='Какой предмет бот не находит?', padding=10, font=('Segoe UI', 11)).pack()
        for label in labels:
            ttk.Button(win, text=label, width=30, command=(lambda v=label: (answer.__setitem__('value', v), win.destroy()))).pack(padx=10, pady=3)
        ttk.Button(win, text='Отмена', command=win.destroy).pack(pady=8)
        win.focus_force()
        self.root.wait_window(win)
        done.set()

    def _pump(self):
        postponed = []
        try:
            while True:
                kind, data = self.events.get_nowait()
                if kind == 'log':
                    self.write_log(*data)
                elif kind == 'instances':
                    self._show_instances(data)
                elif kind == 'instances_error':
                    self.status.set(f'Ошибка поиска BlueStacks: {data}')
                elif kind in ('pick_point', 'pick_scene', 'pick_label'):
                    if self.dialog_open:
                        postponed.append((kind, data))
                        continue
                    self.dialog_open = True
                    try:
                        handler = {'pick_point': self._dialog_point, 'pick_scene': self._dialog_scene, 'pick_label': self._dialog_label}[kind]
                        handler(*data)
                    finally:
                        self.dialog_open = False
                else:
                    if not kind == 'stopped':
                        continue
                    if any(w.alive() for w in self.workers.values()):
                        continue
                    self.stop_button.configure(state='disabled')
                    self.learn_button.configure(state='disabled')
                    self.status.set('Все боты остановлены.')
        except queue.Empty:
            pass
        for item in postponed:
            self.events.put(item)
        self.root.after(80, self._pump)

    def on_close(self):
        self.stop()
        self._save_settings()
        self.root.after(400, self.root.destroy)


def main():
    bot._enable_dpi_awareness()
    _patch_bot_subprocess()
    root = tk.Tk()
    try:
        root.iconbitmap(default=str(BASE / 'dreamscape.ico'))
    except tk.TclError:
        pass
    App(root)
    root.mainloop()

if __name__ == '__main__':
    main()
