# Архитектура

Пайплайн бота восстановлен по логам и данным; исходники вне репозитория.

## Цикл работы (auto mode)

1. **Выбор эмуляторов.** ADB-устройства (BlueStacks на `127.0.0.1:5555` и хэш-имена вида `080e956b7b87fbfc`). Отображаемые имена — `dreamscape_profiles.json`.
2. **Старт этапа.** В игре открыт этап «Воспоминания о грезах» и нажат старт. Лог: `AUTO MODE: 52 maps loaded (40 solo, 12 co-op)`.
3. **Распознавание карты.** Скриншот (adb screencap) → сходство с сохранённой сценой `dreamscape_scenes/<map>.png` (в т.ч. варианты `__2`/`__3`). Лог: `Распознан этап (91%): Stable (Season 2); разрешение 540 x 960`.
4. **Калибровка тапов.** Лог: `Screen layout calibrated: vertical offset -46px` — сдвиг вертикального смещения кликов. При «непопавших» кликах искать именно эту строку.
5. **OCR.** RapidOCR, модель PPOCRv5 (лог: `OCR: ... ESLAV/PPOCRV5`, ru+en). Читает: список целей наверху сцены, текст сцены, экраны завершённости. Нераспознанный текст: `Ignored OCR text: [...]`.
6. **Клики.** По 3 предмета за раунд: `Tap round N (total K)`, далее строки вида `'OCR-текст' -> 'имя': (x, y), confidence NN%`. (x, y) в логе — **пиксели** в 540×960; в `dreamscape-learned.json` хранятся **проценты**. Пауза между кликами — `pause_min`–`pause_max` с (при `random_pause: true`).
7. **Заучивание.** Неизвестная цель → в окне открывается кликабельный скриншот; один клик пользователя → координата сохраняется в `dreamscape-learned.json` под ключом-сырым OCR-текстом. Отмена → `Learning failed: Coordinate learning was cancelled.`
8. **Завершение стадии.** Экран «Stage N complete: M tap rounds» + `Completion OCR: [...]` → ожидание следующей стадии. Строки `Targets are temporarily unreadable, but no completion screen is visible. Continuing to wait...` — нормальное состояние ожидания, не ошибка.
9. **Параллельность.** Все отмеченные эмуляторы идут одновременно; у каждого свой лог `logs/<дата>_<время>_<эмулятор>_app.log`.

## Поток данных

```
adb screencap → match сцены (какая карта) → OCR (список целей)
  → lookup в dreamscape-learned.json (mapId → предмет → [x%, y%])
  → adb tap (проценты → пиксели 540×960, + сдвиг калибровки) → цикл по раундам
```

## Id карт

Наблюдены в данных: `snow-lodge`, `ferris-wheel`, `amusement-park`, `reading-room`, `lighthouse`, `repair-shop`, `garden-season-5`, `hangar-season-5`, `kitchen-season-5`, `bedroom-season-5`, `barracks`, `market`, `office`, `outpost`, `stable`, `custom-N`.

Важно: 52 карты вшиты в exe (реестр карт не виден в репо); папка `dreamscape_scenes/` хранит только фактически захваченные/наученные сцены, а `dreamscape-learned.json` — координаты предметов по тем же id.

## Идентификаторы

- Эмулятор: `127.0.0.1:5555` или 16-значный hex-хэш (`080e956b7b87fbfc`) — используются и в именах логов, и в `dreamscape_profiles.json`.
- Карты: kebab-case id (англ.), у кастомных — `custom-<N>` с именем из `dreamscape_custom_maps.json`.
