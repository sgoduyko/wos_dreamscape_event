'''Run the Dreamscape bot: python -m dreamscape_bot (needs src/ on the path).'''
import sys
from pathlib import Path

package_parent = str(Path(__file__).resolve().parents[1])
if package_parent not in sys.path:
    sys.path.insert(0, package_parent)

if __name__ == '__main__':
    # import is inside the guard: a broken/missing cards/ raises DreamscapeError
    # while the package __init__ is still running, before the class is bound.
    try:
        from dreamscape_bot.cli import main
        raise SystemExit(main())
    except SystemExit:
        raise
    except KeyboardInterrupt:
        raise SystemExit(130)
    except Exception as exc:
        if type(exc).__name__ == 'DreamscapeError':
            print('Ошибка: ' + str(exc), file=sys.stderr)
            raise SystemExit(1)
        raise
