"""Run from the repository's top folder: python3 -m unittest"""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PLUGIN = ROOT / "plugins" / "job-shortlist"
sys.path.insert(0, str(PLUGIN / "scripts"))
