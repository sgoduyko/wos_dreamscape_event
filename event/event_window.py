'''Окно сцены стенда (FR-008, T011): просмотр той же картинки, что бот
получает как ADB-скриншот (PNG 720x1280, scene_render.py).

Клик мышью по сцене = тап: тот же hit-test (R9), что ADB `input tap` —
удобно проверять стенд руками, не поднимая бота.

Вспомогательный компонент: закрытие окна НЕ останавливает событие;
обновление - при смене состояния (удаление предмета / переход этапа);
Ctrl+C закрывает окно orderly (mainloop возвращает управление в main()).
tkinter живёт на ОСНОВНОМ потоке (mainloop()), сервер ADB - на фоновом.
'''

from __future__ import annotations

import base64
import io
import tkinter as tk
from pathlib import Path

from scene_render import SCREEN_H, SCREEN_W

POLL_MS = 250


def _enable_dpi_awareness():
    try:
        import ctypes
        ctypes.windll.shcore.SetProcessDpiAwareness(1)
    except Exception:
        pass


class SceneWindow:
    '''tkinter-вьювер текущей сцены стенда; клик мышью = тап (тот же hit-test, R9).'''

    def __init__(self, scene, state, stop_event):
        _enable_dpi_awareness()
        self.state = state
        self.stop_event = stop_event
        self._last_key: 'tuple | None' = None
        self._photo = None
        self._root = tk.Tk()
        self._root.title(f'Стенд события: {scene.id}')
        self._root.protocol('WM_DELETE_WINDOW', self.close)  # закрытие окна != стоп
        self._label = tk.Label(self._root, bg='#101218')
        self._label.pack(padx=4, pady=4)
        self._label.bind('<Button-1>', self._on_click)
        screen_w = self._root.winfo_screenwidth()
        screen_h = self._root.winfo_screenheight()
        # влезает нативное 720x1280 - показываем в полный размер, иначе 540x960
        if screen_w - 40 >= SCREEN_W and screen_h - 120 >= SCREEN_H:
            self._display_size = (SCREEN_W, SCREEN_H)
        else:
            self._display_size = (int(SCREEN_W * 0.75), int(SCREEN_H * 0.75))
        self._update_once(force=True)
        x = max(0, (screen_w - self._display_size[0]) // 2)
        y = max(0, (screen_h - self._display_size[1]) // 2)
        self._root.geometry(f'+{x}+{y}')

    def mainloop(self) -> 'None':
        '''Запускать на основном потоке; возвращает, когда окно закрыто.'''

        self._root.after(POLL_MS, self._poll)
        self._root.mainloop()

    def _poll(self) -> 'None':
        if self._root is None:
            return
        try:
            self._update_once()
        except Exception:
            pass  # окно не должно ронять событие
        if self._root is not None and not self.stop_event.is_set():
            self._root.after(POLL_MS, self._poll)

    def _on_click(self, event: 'tk.Event') -> 'None':
        '''Клик мышью по картинке = тап: координаты окна -> координаты сцены
        (720x1280), дальше тот же hit-test (R9), что ADB `input tap`.
        Потокобезопасно: handle_tap работает под self._lock EventState.'''

        try:
            x = int(round(event.x * SCREEN_W / self._display_size[0]))
            y = int(round(event.y * SCREEN_H / self._display_size[1]))
            name, detail = self.state.handle_tap(x, y)
            self.state.log.info(f'tap (mouse): {x} {y} -> {detail}'
                                + (f' ({name})' if name else ''))
            self._update_once()  # перерисовать сразу, не дожидаясь полла
        except Exception:
            pass  # окно не должно ронять событие

    def _update_once(self, force: 'bool' = False) -> 'None':
        key = self.state.snapshot_key()
        if not force and key == self._last_key:
            return
        from PIL import Image  # локально: PIL уже зависимость scene_render
        png = self.state.screenshot()
        image = Image.open(io.BytesIO(png))
        if image.size != self._display_size:
            image = image.resize(self._display_size)
        buffer = io.BytesIO()
        image.save(buffer, format='PNG')
        self._photo = tk.PhotoImage(data=base64.b64encode(buffer.getvalue()).decode('ascii'))
        self._label.configure(image=self._photo)
        self._last_key = key
        try:
            self._root.title(f'Стенд события: {self.state.describe()}')
        except Exception:
            pass

    def close(self) -> 'None':
        try:
            if self._root is not None:
                self._root.destroy()
        except Exception:
            pass
        self._root = None
