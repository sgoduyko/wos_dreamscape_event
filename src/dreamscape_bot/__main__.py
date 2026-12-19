'''Run the Dreamscape bot: python -m dreamscape_bot (needs src/ on the path).'''
import sys
from pathlib import Path

package_parent = str(Path(__file__).resolve().parents[1])
if package_parent not in sys.path:
    sys.path.insert(0, package_parent)

from dreamscape_bot.cli import main

if __name__ == '__main__':
    raise SystemExit(main())
