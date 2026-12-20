#!/usr/bin/env python3
"""Кроссплатформенный билдер бота Dreamscape из исходников src/.

PyInstaller не кросс-компилирует: каждая платформа собирается на своей ОС
(make build-windows — на Windows, make build-macos — на macOS,
make build-linux — на Linux).

Результат (обе папки — в корне репозитория, в .gitignore):
  build-result/dist/Dreamscape/             — onedir-приложение (Dreamscape + _internal)
  build-result/installers/<имя>.zip|tar.gz  — «установочник» (архив onedir)
Промежуточные файлы (PyInstaller workpath) — в build-temp/.

Запуск:
  python build/build.py [--target auto|windows|macos|linux]
                        [--version 1.0.0]
                        [--python /путь/к/python]
                        [--ensure-venv]
"""
from __future__ import annotations

import argparse
import hashlib
import os
import platform
import shutil
import subprocess
import sys
import tarfile
import zipfile
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
BUILD = Path(__file__).resolve().parent
RESULT = REPO / 'build-result'  # итог сборки: onedir + архив
TEMP = REPO / 'build-temp'      # промежуточные файлы сборки
DIST = RESULT / 'dist'
WORK = TEMP / 'work'
INSTALLERS = RESULT / 'installers'
APPNAME = 'Dreamscape'

# Вывод всегда в UTF-8 (консоль Windows — CP866, при перенаправлении — локаль).
for _s in (sys.stdout, sys.stderr):
    try:
        _s.reconfigure(encoding='utf-8', errors='replace')
    except Exception:
        pass


class BuildError(Exception):
    pass


def log(msg: str) -> None:
    print(f'[build] {msg}', flush=True)


def die(msg: str) -> None:
    print(f'[build] ОШИБКА: {msg}', file=sys.stderr, flush=True)
    sys.exit(1)


def current_target() -> str:
    if sys.platform.startswith('win'):
        return 'windows'
    if sys.platform == 'darwin':
        return 'macos'
    return 'linux'


def arch_name(target: str) -> str:
    m = platform.machine().lower()
    if m in ('amd64', 'x86_64', 'x64'):
        return 'x64' if target == 'windows' else 'x86_64'
    if m in ('arm64', 'aarch64'):
        return 'arm64'
    return m


def _probe(py: str, code: str) -> str | None:
    try:
        r = subprocess.run([py, '-c', code], capture_output=True, text=True, timeout=60)
        return r.stdout.strip() if r.returncode == 0 else None
    except Exception:
        return None


def pick_python(explicit: str | None) -> list[tuple[str, str]]:
    """Кандидаты-интерпретаторы для build-venv (в порядке предпочтения):
    версия >= 3.12 (исходник использует PEP 701 f-strings) и установлен
    tkinter (GUI-модуль импортируется на этапе анализа PyInstaller)."""
    cands: list[str] = []
    if explicit:
        cands.append(explicit)
    if os.environ.get('DREAMSCAPE_BUILD_PYTHON'):
        cands.append(os.environ['DREAMSCAPE_BUILD_PYTHON'])
    cands.append(sys.executable)
    for name in ('python3', 'python'):
        p = shutil.which(name)
        if p:
            cands.append(p)
    if sys.platform.startswith('win'):
        try:
            r = subprocess.run(['py', '-0p'], capture_output=True, text=True, timeout=60)
            for line in r.stdout.splitlines():
                if '-V:' not in line:
                    continue
                parts = line.split()
                if parts:
                    cands.append(parts[-1])
        except Exception:
            pass
    found: list[tuple[str, str]] = []
    seen: set[str] = set()
    for c in cands:
        c = str(Path(c).expanduser())
        key = c.lower()
        if key in seen:
            continue
        seen.add(key)
        ver = _probe(c, 'import sys; print(".".join(map(str, sys.version_info[:3])))')
        if not ver:
            continue
        try:
            major, minor = (int(x) for x in ver.split('.')[:2])
        except ValueError:
            continue
        if (major, minor) < (3, 12):
            continue
        if _probe(c, 'import tkinter; print(1)'):
            found.append((c, ver))
    if not found:
        die('не найден Python >= 3.12 с tkinter (нужен для GUI-модуля; исходник '
            'использует синтаксис f-строк 3.12+). Установите CPython '
            '(python.org/Store) или укажите --python /путь/к/python')
    return found


def run(cmd: list, **kw) -> None:
    log('$ ' + ' '.join(str(x) for x in cmd))
    r = subprocess.run([str(x) for x in cmd], **kw)
    if r.returncode != 0:
        raise BuildError(f'команда завершилась с кодом {r.returncode}')


def venv_python(venv: Path) -> Path:
    return venv / ('Scripts/python.exe' if sys.platform.startswith('win') else 'bin/python')


def _venv_ok(py: Path) -> bool:
    return py.exists() and (
        subprocess.run([str(py), '-m', 'pip', '--version'],
                       capture_output=True, text=True).returncode == 0)


def ensure_venv(cands: list[tuple[str, str]]) -> Path:
    venv = BUILD / '.venv'
    py = venv_python(venv)
    if _venv_ok(py):
        log(f'использую существующий venv: {venv}')
    else:
        if venv.exists():
            log(f'существующий venv битый (нет pip) — пересоздаю')
            shutil.rmtree(venv, ignore_errors=True)
        last_err: BuildError | None = None
        for c, ver in cands:
            try:
                log(f'создаю venv {venv} из {c} (Python {ver})')
                run([c, '-m', 'venv', venv])
                if not _venv_ok(py):
                    raise BuildError('venv создан, но pip в нём не работает')
                break
            except BuildError as e:
                last_err = e
                log(f'не удалось ({e}); пробую следующий интерпретатор')
                if venv.exists():
                    shutil.rmtree(venv, ignore_errors=True)
        if last_err is not None and not _venv_ok(py):
            die(f'не удалось создать venv ни на одном из {len(cands)} интерпретаторов: {last_err}')
    try:
        run([py, '-m', 'pip', 'install', '-q', '--upgrade', 'pip'])
        run([py, '-m', 'pip', 'install', '-q', '-r', str(BUILD / 'requirements-build.txt')])
        ensure_models(py)
    except BuildError as e:
        die(str(e))
    return py


def ensure_models(py: Path) -> None:
    """OCR-модели rapidocr в пакете (в свежий venv их нет — качаем;
    состав совпадает с _internal/rapidocr/models оригинального exe)."""
    log('проверяю/качаю OCR-модели rapidocr')
    run([py, str(BUILD / 'fetch_models.py')])


def copy_adb(outdir: Path, target: str) -> None:
    """Копируем adb рядом с приложением. find_adb() в боте ищет
    <папка приложения>/adb.exe (на unix имя — просто имя файла)."""
    placed: list[str] = []
    if target == 'windows':
        for p in [REPO / 'adb.exe', *sorted(REPO.glob('AdbWin*.dll'))]:
            if p.is_file():
                shutil.copy2(p, outdir / p.name)
                placed.append(p.name)
    else:
        src: Path | None = None
        cand = REPO / 'vendor' / 'adb' / target
        if cand.is_file():
            src = cand
        else:
            found = shutil.which('adb')
            if found:
                src = Path(found)
        if src is not None:
            shutil.copy2(src, outdir / 'adb.exe')
            placed.append(f'adb.exe (из {src})')
    if placed:
        log('adb в составе: ' + ', '.join(placed))
    else:
        log('ВНИМАНИЕ: adb не найден — в рантайме бот будет искать adb в PATH')


def package(outdir: Path, target: str, name: str) -> Path:
    """Собираем архив: содержимое onedir лежит в корне архива (распаковать
    рядом с игровыми данными — как оригинальный exe)."""
    INSTALLERS.mkdir(parents=True, exist_ok=True)
    if target == 'windows':
        arc = INSTALLERS / f'{name}.zip'
        with zipfile.ZipFile(arc, 'w', zipfile.ZIP_DEFLATED) as z:
            for p in sorted(outdir.rglob('*')):
                z.write(p, str(p.relative_to(outdir)).replace(os.sep, '/'))
    else:
        arc = INSTALLERS / f'{name}.tar.gz'
        with tarfile.open(arc, 'w:gz') as t:
            for p in sorted(outdir.rglob('*')):
                t.add(p, arcname=str(p.relative_to(outdir)).replace(os.sep, '/'))
    if target == 'macos' and shutil.which('hdiutil'):
        dmg = INSTALLERS / f'{name}.dmg'
        stage = INSTALLERS / f'.{name}.stage'
        if stage.exists():
            shutil.rmtree(stage)
        stage.mkdir()
        shutil.copytree(outdir, stage / name)
        run(['hdiutil', 'create', '-volname', name, '-srcfolder', str(stage),
             '-ov', '-format', 'UDZO', str(dmg)])
        shutil.rmtree(stage)
    return arc


def main() -> None:
    ap = argparse.ArgumentParser(description='Билдер Dreamscape (PyInstaller onedir)')
    ap.add_argument('--target', choices=['auto', 'windows', 'macos', 'linux'],
                    default='auto', help='платформа сборки (по умолчанию — текущая ОС)')
    ap.add_argument('--version', default=os.environ.get('DREAMSCAPE_VERSION', '1.0.0'))
    ap.add_argument('--python', help='базовый интерпретатор для build-venv')
    ap.add_argument('--ensure-venv', action='store_true',
                    help='только создать/обновить build/.venv и выйти')
    args = ap.parse_args()

    target = current_target() if args.target == 'auto' else args.target
    if target != current_target():
        die(f'кросс-компиляция не поддерживается: текущая ОС — {current_target()!r}, '
            f'а запрошена {target!r}. Соберите make build-{target} на самой {target}.')

    cands = pick_python(args.python)
    py = ensure_venv(cands)

    if args.ensure_venv:
        log('venv готов: ' + str(py))
        return

    arch = arch_name(target)
    name = f'{APPNAME}-{args.version}-{target}-{arch}'
    for d in (DIST, WORK):
        if d.exists():
            shutil.rmtree(d)
    WORK.mkdir(parents=True, exist_ok=True)
    env = dict(os.environ, DREAMSCAPE_REPO=str(REPO), DREAMSCAPE_VERSION=args.version)
    try:
        run([py, '-m', 'PyInstaller', str(BUILD / 'dreamscape.spec'),
             '--distpath', str(DIST), '--workpath', str(WORK), '--noconfirm'], env=env)
    except BuildError as e:
        die(str(e))

    outdir = DIST / 'Dreamscape'
    if not outdir.is_dir():
        die(f'PyInstaller не создал {outdir}')
    copy_adb(outdir, target)
    arc = package(outdir, target, name)
    sha = hashlib.sha256(arc.read_bytes()).hexdigest()
    size_mb = arc.stat().st_size / 1e6
    log(f'ГОТОВО: {arc} ({size_mb:.1f} МБ, sha256 {sha})')


if __name__ == '__main__':
    main()
