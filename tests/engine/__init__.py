"""Run the authored application with the same absolute imports as run.py."""
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2]/"source"))
