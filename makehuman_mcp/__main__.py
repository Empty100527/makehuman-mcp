# -*- coding: utf-8 -*-
"""Allow ``python -m makehuman_mcp`` in addition to the console script."""
import sys

from . import main

if __name__ == "__main__":
    sys.exit(main())
