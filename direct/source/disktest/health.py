"""Device observations must be supplied by the operating system."""
from .model import Unsafe


def observe(device, phase, effect_epoch, commands):
    raise Unsafe("Hardware observation pending")
