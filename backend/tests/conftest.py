from __future__ import annotations

import os
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

# Isolate tests from the developer's project data.
os.environ.setdefault("PLAN2BUILD_DATA", tempfile.mkdtemp(prefix="plan2build-test-"))
