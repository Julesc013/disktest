"""Shared numerical and Linux runtime constants."""


MIB = 1024 ** 2


GIB = 1024 ** 3


MAX_JSON_NESTING = 128


PROFILES = ("inventory", "read", "metadata", "hdd", "ssd")


KNOWN_HP_MODELS = ("MM2000JEFRC", "LK0200GEYMR")


SAFE_PATH = "/usr/sbin:/usr/bin:/sbin:/bin"


INVENTORY_MODES = ("auto", "adaptive", "stock", "kernel", "custom", "none")


# Native lsblk human listing only. Machine discovery remains independent.
STOCK_INVENTORY_PROFILES = (
    (120, "NAME,SIZE,TYPE,MODEL,SERIAL,TRAN,RO,LOG-SEC,PHY-SEC,MOUNTPOINTS"),
    (100, "NAME,SIZE,TYPE,MODEL,SERIAL,TRAN,RO,MOUNTPOINT"),
    (80, "NAME,SIZE,MODEL,SERIAL,RO,MOUNTPOINT"),
    (60, "NAME,SIZE,SERIAL,RO,MOUNTPOINT"),
    (40, "NAME,SIZE,RO,MOUNTPOINT"),
    (0, "NAME,SIZE"),
)
