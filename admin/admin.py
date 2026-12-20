'''Dreamscape map admin — read-only admin panel for all map data.

Run: build/.venv/Scripts/python admin/admin.py   (or: make admin)
Flag --smoke: print a data summary and exit (code 0 = ok, 1 = fatal data error).

Layout (contracts/ui-contract.md): master-detail — the map list is always
visible on the left, the opened map on the right; the toolbar carries the
language switch, «Refresh» and the two layer checkboxes.
'''

from __future__ import annotations
import argparse
import sys
from collections import Counter
from pathlib import Path

import tkinter as tk
from tkinter import ttk

from PIL import Image, ImageTk

import admin_data
from admin_data import (DataLayer, DataSnapshot, MapInfo, ItemInfo,
                        ORIGIN_BASE, ORIGIN_CUSTOM, SRC_BASE, SRC_OVERRIDE, SRC_LEARNED)

REF_W, REF_H = admin_data.REF_W, admin_data.REF_H  # 540x960, marker percents are relative to it

SRC_COLORS = {SRC_BASE: '#1565c0', SRC_OVERRIDE: '#e65100', SRC_LEARNED: '#2e7d32'}
SRC_ORDER = (SRC_BASE, SRC_OVERRIDE, SRC_LEARNED)

STR = {
    'ru': {
        'title': 'Dreamscape — администратор карт',
        'select_map': 'Выберите карту в списке',
        'base_group': 'База карт',
        'custom_group': 'Кастомные карты',
        'col_name': 'Имя', 'col_id': 'id', 'col_season': 'Сезон', 'col_type': 'Тип',
        'season_na': '—', 'type_na': '—', 'type_solo': 'solo', 'type_coop': 'co-op',
        'points': 'Точки', 'labels': 'Подписи', 'refresh': 'Refresh',
        'src_base_file': 'Файлы базы карт',
        'src_override': 'Дозагрузка координат',
        'src_learned': 'Заученные ботом',
        'no_coords_title': 'Предметы без координат:',
        'no_data': 'Нет данных по этой карте',
        'no_screenshot': 'нет скриншота',
        'legend': 'Легенда:',
        'status_maps': 'Карт: {n}',
        'status_errors': 'Ошибки данных ({n}): {first}',
    },
    'en': {
        'title': 'Dreamscape — Map Admin',
        'select_map': 'Select a map from the list',
        'base_group': 'Map database',
        'custom_group': 'Custom maps',
        'col_name': 'Name', 'col_id': 'id', 'col_season': 'Season', 'col_type': 'Type',
        'season_na': '—', 'type_na': '—', 'type_solo': 'solo', 'type_coop': 'co-op',
        'points': 'Points', 'labels': 'Labels', 'refresh': 'Refresh',
        'src_base_file': 'Map base files',
        'src_override': 'Coordinate overrides',
        'src_learned': 'Learned by bot',
        'no_coords_title': 'Items without coordinates:',
        'no_data': 'No data for this map',
        'no_screenshot': 'no screenshot',
        'legend': 'Legend:',
        'status_maps': 'Maps: {n}',
        'status_errors': 'Data errors ({n}): {first}',
    },
}

FONT_GROUP = ('Segoe UI', 10, 'bold')
FONT_MARK = ('Segoe UI', 9)


def _clamp(value: float) -> float:
    '''Clamp a screen-percent coordinate into 0..100 (data-model.md Validation Rules).'''
    return min(max(value, 0.0), 100.0)


class AdminApp:
    def __init__(self, root: tk.Tk, layer: DataLayer):
        self.root = root
        self.layer = layer
        self.lang = 'ru'  # default ru, not persisted (spec Assumptions)
        self.show_points = tk.BooleanVar(value=True)   # DisplaySettings.show_points
        self.show_labels = tk.BooleanVar(value=True)   # DisplaySettings.show_labels
        self.snapshot: DataSnapshot | None = None
        self.current: MapInfo | None = None
        self._photo = None
        self._last_canvas_size = (0, 0)
        self._build()
        self.refresh(keep_selection=False)  # also auto-selects the first map

    # ---------- layout ----------

    @property
    def S(self) -> dict:
        return STR[self.lang]

    def _build(self) -> None:
        S = self.S
        self.root.title(S['title'])
        self.root.geometry('1280x820')
        self.root.minsize(900, 560)

        # Toolbar (top, full width — contracts/ui-contract.md §2)
        bar = ttk.Frame(self.root, padding=(8, 4))
        bar.pack(side='top', fill='x')
        self.combo_lang = ttk.Combobox(bar, values=('ru', 'en'), state='readonly', width=5)
        self.combo_lang.set(self.lang)
        self.combo_lang.bind('<<ComboboxSelected>>', self._on_lang)
        self.combo_lang.pack(side='left')
        self.btn_refresh = ttk.Button(bar, text=S['refresh'], command=self._on_refresh)
        self.btn_refresh.pack(side='left', padx=(12, 0))
        self.chk_points = ttk.Checkbutton(bar, text=S['points'], variable=self.show_points,
                                          command=self.render_map)
        self.chk_points.pack(side='left', padx=(12, 0))
        self.chk_labels = ttk.Checkbutton(bar, text=S['labels'], variable=self.show_labels,
                                          command=self.render_map)
        self.chk_labels.pack(side='left', padx=(12, 0))

        # Master-detail panes (FR-017)
        paned = ttk.PanedWindow(self.root, orient='horizontal')
        paned.pack(fill='both', expand=True)

        left = ttk.Frame(paned)
        paned.add(left, weight=1)
        self.tree = ttk.Treeview(left, columns=('id', 'season', 'type'),
                                 show='tree headings', selectmode='browse')
        self.tree.column('#0', width=240, minwidth=140)
        self.tree.column('id', width=170, minwidth=100, anchor='w')
        self.tree.column('season', width=60, anchor='center')
        self.tree.column('type', width=60, anchor='center')
        self.tree.tag_configure('group', font=FONT_GROUP)
        vsb = ttk.Scrollbar(left, orient='vertical', command=self.tree.yview)
        self.tree.configure(yscrollcommand=vsb.set)
        self.tree.pack(side='left', fill='both', expand=True)
        vsb.pack(side='right', fill='y')
        self.tree.bind('<<TreeviewSelect>>', self._on_select)

        right = ttk.Frame(paned)
        paned.add(right, weight=3)
        self.canvas = tk.Canvas(right, bg='#ffffff', highlightthickness=0)
        self.canvas.pack(fill='both', expand=True)
        self.canvas.bind('<Configure>', self._on_canvas_resize)

        self.legend_bar = ttk.Frame(right)
        self.legend_bar.pack(fill='x', padx=4, pady=(2, 0))
        self.no_coords_title = ttk.Label(right, text=S['no_coords_title'])
        self.no_coords_title.pack(anchor='w', padx=8)
        self.no_coords_box = tk.Listbox(right, height=4, exportselection=False)
        self.no_coords_box.pack(fill='x', padx=8, pady=(0, 4))

        self.status = ttk.Label(self.root, text='', anchor='w', relief='sunken', padding=(8, 2))
        self.status.pack(side='bottom', fill='x')
        self._apply_static_strings()

    def _apply_static_strings(self) -> None:
        S = self.S
        self.root.title(S['title'])
        self.tree.heading('#0', text=S['col_name'])
        self.tree.heading('id', text=S['col_id'])
        self.tree.heading('season', text=S['col_season'])
        self.tree.heading('type', text=S['col_type'])
        for group, key in (('g_base', 'base_group'), ('g_custom', 'custom_group')):
            if self.tree.exists(group):
                self.tree.item(group, text=S[key])
        self.btn_refresh.config(text=S['refresh'])
        self.chk_points.config(text=S['points'])
        self.chk_labels.config(text=S['labels'])
        self.no_coords_title.config(text=S['no_coords_title'])

    # ---------- map list (US1) ----------

    def _map_values(self, m: MapInfo) -> tuple:
        S = self.S
        season = m.season if m.season is not None else S['season_na']
        if m.coop is None:
            mtype = S['type_na']
        else:
            mtype = S['type_coop'] if m.coop else S['type_solo']
        return (m.id, season, mtype)

    def _rebuild_tree(self, select_id: str | None) -> None:
        self.tree.delete(*self.tree.get_children())
        base = [m for m in self.snapshot.maps if m.origin == ORIGIN_BASE]
        custom = [m for m in self.snapshot.maps if m.origin == ORIGIN_CUSTOM]
        g_base = self.tree.insert('', 'end', iid='g_base', text=self.S['base_group'],
                                  tags=('group',), open=True)
        for m in base:
            self.tree.insert(g_base, 'end', iid=m.id, text=m.name, values=self._map_values(m))
        g_custom = self.tree.insert('', 'end', iid='g_custom', text=self.S['custom_group'],
                                    tags=('group',), open=True)
        for m in custom:
            self.tree.insert(g_custom, 'end', iid=m.id, text=m.name, values=self._map_values(m))
        self._selected_id = None
        if select_id and self.tree.exists(select_id):
            self._select_map_id(select_id)

    def _select_map_id(self, map_id: str) -> None:
        self.tree.selection_set(map_id)
        self.tree.see(map_id)
        self._open_map(map_id)

    def _auto_select_first(self) -> None:
        first = self.tree.get_children('g_base') or self.tree.get_children('g_custom')
        if first:
            self._select_map_id(first[0])

    def _open_map(self, map_id: str) -> None:
        self.current = next((m for m in self.snapshot.maps if m.id == map_id), None)
        self._selected_id = map_id if self.current else None
        self.render_map()

    def _on_select(self, _event=None) -> None:
        sel = self.tree.selection()
        if not sel:
            return
        iid = sel[0]
        if iid in ('g_base', 'g_custom'):
            return
        self._open_map(iid)

    # ---------- status ----------

    def _set_status(self) -> None:
        if not self.snapshot:
            return
        S = self.S
        if self.snapshot.errors:
            self.status.config(text=S['status_errors'].format(
                n=len(self.snapshot.errors), first=self.snapshot.errors[0]))
        else:
            self.status.config(text=S['status_maps'].format(n=len(self.snapshot.maps)))
    # ---------- map view (US2) ----------

    def _field_geometry(self, cw: int, ch: int, m: MapInfo | None):
        '''(offx, offy, field_w, field_h, has_png): the 540:960 field centred in the canvas.'''
        img_size = None
        if m is not None and m.scene_png is not None:
            try:
                with Image.open(m.scene_png) as im:
                    img_size = im.size
            except Exception:
                img_size = None
        if img_size is not None:
            scale = min(cw / img_size[0], ch / img_size[1], 2.0)
        else:
            scale = min(cw / REF_W, ch / REF_H, 2.0)
        fw = max(int((img_size[0] if img_size else REF_W) * scale), 10)
        fh = max(int((img_size[1] if img_size else REF_H) * scale), 10)
        return (max((cw - fw) // 2, 0), max((ch - fh) // 2, 0), fw, fh, img_size is not None)

    def _render_legend(self, sources: set) -> None:
        for child in self.legend_bar.winfo_children():
            child.destroy()
        S = self.S
        ttk.Label(self.legend_bar, text=S['legend']).pack(side='left', padx=(0, 6))
        for src in SRC_ORDER:
            if src not in sources:
                continue
            ttk.Label(self.legend_bar, text='●', foreground=SRC_COLORS[src],
                      font=('Segoe UI', 12)).pack(side='left', padx=(8, 2))
            ttk.Label(self.legend_bar, text=S[f'src_{src}']).pack(side='left', padx=(0, 10))

    def _render_no_coords(self, items: list) -> None:
        self.no_coords_box.delete(0, 'end')
        for it in items:
            self.no_coords_box.insert('end', self.label_text(it))

    def label_text(self, it: ItemInfo) -> str:
        '''Item label in the active language (FR-011): data-model.md Item.label_ru/label_en.'''
        return it.label_ru if self.lang == 'ru' else it.label_en

    def render_map(self) -> None:
        canvas = self.canvas
        canvas.delete('all')
        cw, ch = canvas.winfo_width(), canvas.winfo_height()
        self._last_canvas_size = (cw, ch)
        m = self.current
        if cw < 60 or ch < 60:
            return
        if m is None:
            canvas.create_text(cw / 2, ch / 2, text=self.S['select_map'], anchor='center', fill='#888888')
            self._render_legend(set())
            self._render_no_coords([])
            return
        offx, offy, fw, fh, has_png = self._field_geometry(cw, ch, m)
        # FR-014 / data-model.md Validation Rules: a map with no items at all
        # shows the «нет данных» message; the placeholder caption takes its place
        # so the two messages never overlap.
        empty = not m.items
        placeholder_caption = self.S['no_data'] if empty else self.S['no_screenshot']
        if has_png:
            try:
                with Image.open(m.scene_png) as im:
                    im = im.convert('RGB').resize((fw, fh))
                self._photo = ImageTk.PhotoImage(im)
                canvas.create_image(offx, offy, anchor='nw', image=self._photo)
                if empty:
                    canvas.create_text(offx + fw / 2, offy + fh / 2,
                                       text=self.S['no_data'], anchor='center',
                                       fill='#333333', font=('Segoe UI', 11, 'bold'))
            except Exception:
                self._photo = None
                canvas.create_rectangle(offx, offy, offx + fw, offy + fh,
                                        fill='#f0f0f0', outline='#bbbbbb', dash=(4, 4))
                canvas.create_text(offx + fw / 2, offy + fh / 2,
                                   text=placeholder_caption, anchor='center', fill='#888888')
        else:
            canvas.create_rectangle(offx, offy, offx + fw, offy + fh,
                                    fill='#f0f0f0', outline='#bbbbbb', dash=(4, 4))
            canvas.create_text(offx + fw / 2, offy + fh / 2,
                               text=placeholder_caption, anchor='center', fill='#888888')
        no_coords: list = []
        for it in m.items:
            if it.x_pct is None or it.y_pct is None:
                no_coords.append(it)
                continue
            fx = offx + _clamp(it.x_pct) / 100.0 * fw
            fy = offy + _clamp(it.y_pct) / 100.0 * fh
            color = SRC_COLORS[it.source]
            if self.show_points.get():
                canvas.create_oval(fx - 5, fy - 5, fx + 5, fy + 5,
                                   fill=color, outline='white', width=1)
            if self.show_labels.get():
                canvas.create_text(fx, fy - 8, text=self.label_text(it), anchor='s',
                                   fill=color, font=FONT_MARK)
        self._render_legend({it.source for it in m.items})
        self._render_no_coords(no_coords)

    def _on_canvas_resize(self, event) -> None:
        # re-render on any size change: a map view, or the «select a map» placeholder
        if (event.width, event.height) != self._last_canvas_size:
            self.render_map()

    # ---------- refresh & language ----------

    def _on_refresh(self) -> None:
        self.refresh(keep_selection=True)

    def refresh(self, keep_selection: bool) -> None:
        prev_id = self._selected_id if keep_selection else None
        try:
            self.snapshot = self.layer.load_all()
        except Exception as exc:  # even a fatal failure must not crash the app (FR-014)
            self.snapshot = DataSnapshot(maps=[], errors=[str(exc)],
                                         ru_dictionary_size=0, scene_count=0)
        self._rebuild_tree(prev_id)
        self._set_status()
        if self.current is None:
            self._auto_select_first()
            return
        still = next((m for m in self.snapshot.maps if m.id == self.current.id), None)
        if still is None:  # the open map disappeared from the data — pick the first again
            self.current = None
            self._selected_id = None
            self._auto_select_first()
            return
        self.current = still
        self.render_map()

    def _on_lang(self, _event=None) -> None:
        self.set_lang(self.combo_lang.get())

    def set_lang(self, lang: str) -> None:
        if lang not in STR or lang == self.lang:
            return
        self.lang = lang
        self._apply_static_strings()
        self._rebuild_tree(self._selected_id)
        self.render_map()

    # ---------- smoke ----------

def smoke_report(snap: DataSnapshot) -> tuple:
    '''(ascii report text, fatal flag) for the --smoke flag (quickstart S9).'''
    by_origin = Counter(m.origin for m in snap.maps)
    items = Counter()
    with_coords = Counter()
    no_coords = 0
    for m in snap.maps:
        for it in m.items:
            items[it.source] += 1
            if it.x_pct is None or it.y_pct is None:
                no_coords += 1
            else:
                with_coords[it.source] += 1
    lines = [
        'map-admin --smoke: read-only data summary',
        'maps: base={} custom={} total={}'.format(by_origin.get(ORIGIN_BASE, 0),
                                                  by_origin.get(ORIGIN_CUSTOM, 0), len(snap.maps)),
        'items by source: base_file={} override={} learned={} (total {})'.format(
            items.get(SRC_BASE, 0), items.get(SRC_OVERRIDE, 0),
            items.get(SRC_LEARNED, 0), sum(items.values())),
        'items with coords: base_file={} override={} learned={}'.format(
            with_coords.get(SRC_BASE, 0), with_coords.get(SRC_OVERRIDE, 0),
            with_coords.get(SRC_LEARNED, 0)),
        'items without coords: {}'.format(no_coords),
        'scene PNGs: {}'.format(snap.scene_count),
        'ru dictionary entries: {}'.format(snap.ru_dictionary_size),
        'errors: {}'.format(len(snap.errors)) + (
            ' -> ' + '; '.join(snap.errors[:3]) if snap.errors else ''),
    ]
    return '\n'.join(lines), len(snap.maps) == 0


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description='Dreamscape map admin (read-only)')
    parser.add_argument('--smoke', action='store_true',
                        help='print a data summary and exit (code 1 on fatal data error)')
    args = parser.parse_args(argv)
    layer = DataLayer()
    if args.smoke:
        text, fatal = smoke_report(layer.load_all())
        print(text)
        return 1 if fatal else 0
    root = tk.Tk()
    AdminApp(root, layer)
    root.mainloop()
    return 0


if __name__ == '__main__':
    sys.exit(main())
