# Contract: ADB device-side (wire + сервисы)

Контракт эмулятора события как ADB-устройства на
`127.0.0.1:<port>`. Верифицирован против `adb.exe` 37.0.1 (репо) —
подробности и источники: `research.md` R2–R6.

## 1. Transport

- TCP-сервер на `127.0.0.1:<port>`; принимает новые соединения (adb
  server переподключается новым TCP+CNXN); одновременно активна одна
  сессия adb-server'а, старые соединения закрываются.
- Handshake: хост шлёт `A_CNXN` первым; устройство отвечает своим
  `A_CNXN` (arg0=`0x01000001`, arg1=`0x00100000`).
- Баннер устройства (payload CNXN):
  `device::ro.product.name=DreamscapeStand;ro.product.model=DreamscapeStand;ro.product.device=dreamscape;features=shell_v2,cmd,stat_v2,ls_v2`
  (из него `adb devices -l` берёт product/model/device; состояние
  `device` без AUTH).
- `A_AUTH` не шлётся и не ожидается. `A_PING` -> `A_PONG` (обработка
  обязана быть, отправка — нет).

## 2. Формат кадра

```
struct message  // 24 байта LE, затем payload (data_length байт)
    u32 command, arg0, arg1, data_length, data_check, magic
```

- `magic = command ^ 0xFFFFFFFF` — проверяется на приём.
- `data_check = sum(payload) mod 2^32` — считается при отправке
  (приёмом не проверяется, но считается честно).
- `data_length <= 0x00100000` (maxdata).

Команды (hex): `A_CNXN 0x4e584e43`, `A_OPEN 0x4e45504f`,
`A_OKAY 0x59414b4f`, `A_CLSE 0x45534c43`, `A_WRTE 0x45545257`.

## 3. Сессии (streams)

- Хост: `A_OPEN(local_id, 0, service-string)`; устройство:
  `A_OKAY(our_id, their_id)`. Дальше — `A_WRTE` в обе стороны.
- Flow control: устройство шлёт `A_WRTE` и ждёт `A_OKAY`
  (arg1 = our_id) **перед** следующим `A_WRTE`. Чанки <= 64 КБ.
- Закрытие: устройство шлёт `A_CLSE` после конца данных; `A_CLSE` от
  хоста завершает стрим.
- Неизвестный сервис -> `A_CLSE` без данных.

## 4. Сервисы

| Строка OPEN | Отвечает |
|---|---|
| `exec:screencap '-p'` (и любые `exec:` c `screencap`) | RAW-поток: байты текущего PNG-скриншота 720x1280 (начинаются `b'\x89PNG'`), затем CLSE. Exit-code в протоколе нет. |
| `shell,v2,TERM=*,raw:input tap <x> <y>` | обработка тапа (hit-test, R9), ответ shell-v2: кадр stdout (пустой) + кадр exit `0x00000000`, CLSE. rc=0. |
| `shell,v2,...,raw:<иное>` / `shell:<иное>` | shell-v2: пустой stdout + exit 0, CLSE (rc=0). |
| всё остальное | CLSE (rc!=0 у adb CLI). |

shell-v2 фрейм: `[1B id][4B LE len][data]`; id: 1=stdout, 2=stderr,
3=exit (u32 LE код).

## 5. Поведение

- Скриншот отдаётся актуальным на каждый запрос (перерисовка из
  состояния, R7/R8).
- Тап вне сцены / мимо предметов -> ничего, rc=0.
- Таймауты: WRTE без ACK — 15 c (стрим рвётся); idle-соединение — 900 c
  (аварийно; хост сам не обрывает).
- Остановка эмулятора (Ctrl+C): слушатель закрывается; adb server
  пометит transport offline; следующий `adb connect` (или команда)
  переподключится при следующем запуске.

## 6. Требования к окружению

- Один adb server (стандартный, :5037) — используется как есть.
- Порт 5553 по умолчанию; не должен конфликтовать с реальными
  BlueStacks-портами (обычно 5555/5556/...).
- Реальные устройства в `adb devices` не затрагиваются.
