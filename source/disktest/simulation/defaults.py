"""Fictional inputs shared by the disposable providers."""
from pkgutil import get_data
from ..model import Order, Target

# Legacy zipimport can leave __package__ unset until module code returns.
RULES = get_data(__name__.rpartition(".")[0], "trial.json").decode("utf-8")
HDD = Target("fixture-A", 1, "HPE", "hdd", 32, 512, 0, True, True, True)
ORDER = Order("QO000007", "HPE", True)
