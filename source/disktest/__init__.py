"""DiskTest portable station."""


def __getattr__(name):
    # Loose setup must still start if the application's version module is broken.
    if name == "VERSION":
        from .version import VERSION
        return VERSION
    raise AttributeError(name)
