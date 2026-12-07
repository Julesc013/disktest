"""Shared numerical and Linux runtime constants."""


MIB = 1024 ** 2


GIB = 1024 ** 3


MAX_JSON_NESTING = 128


PROFILES = ("inventory", "read", "metadata", "hdd", "ssd")


KNOWN_HP_MODELS = ("MM2000JEFRC", "LK0200GEYMR")


SAFE_PATH = "/usr/sbin:/usr/bin:/sbin:/bin"


INVENTORY_MODES = ("auto", "adaptive", "stock", "kernel", "custom", "none")
