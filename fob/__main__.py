"""`python -m fob` 入口，与 bin/fob 等价。"""

import sys

from .cli import main

if __name__ == "__main__":
    sys.exit(main())
