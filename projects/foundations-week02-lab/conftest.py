import sys
from pathlib import Path

WEEK_ROOT = Path(__file__).parent

if str(WEEK_ROOT) not in sys.path:
    sys.path.insert(0, str(WEEK_ROOT))
