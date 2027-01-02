"""Independent offline setup for DiskTest."""
SETUP_VERSION = "1.0.0"
STATE_SCHEMA = 1


class Problem(Exception):
    def __init__(self, message, code=3):
        super().__init__(message)
        self.code = code
