"""Fictional inputs shared by the disposable providers."""
import json
from pkgutil import get_data
from ..model import Order, Target

# Legacy zipimport can leave __package__ unset until module code returns.
PACKAGE = __name__.rpartition(".")[0]
RULES = get_data(PACKAGE, "trial.json").decode("utf-8")
DRIVES = json.loads(get_data(PACKAGE, "drives.json"))
DIRECT = tuple(DRIVES)
# The fragmented case deliberately exercises reporting across worker boundaries.
FILE_CHECKPOINTS = {"hdd": None, "hpe-ssd": None, "hdd-segmented": 4}
HDD = Target("fixture-A", 1, "HPE", "hdd", 32, 512, 0, True, True, True)
ORDER = Order("QO000007", "HPE", True)
