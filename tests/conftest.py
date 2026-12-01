import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests"))

import fwkit  # noqa: E402

fwkit.isolate_env()  # never let a developer's TB600_* overrides leak into the module constants under test
