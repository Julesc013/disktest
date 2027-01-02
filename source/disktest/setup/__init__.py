"""Independent offline setup for DiskTest."""
SETUP_VERSION = "2.0.0"
STATE_SCHEMA = 2


class Problem(Exception):
    def __init__(self, message, code=3):
        super().__init__(message)
        self.code = code
