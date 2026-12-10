"""Allow `python -m yogan_toolz_mcp`."""

import sys

from yogan_toolz_mcp.server import main

if __name__ == "__main__":
    sys.exit(main())
