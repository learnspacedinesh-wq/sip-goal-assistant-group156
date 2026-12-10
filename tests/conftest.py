import os
import sys
from pathlib import Path

# Fixed reference date so "by 2036" and first-debit dates are reproducible.
os.environ["SIP_TODAY"] = "2026-12-09"
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
