"""Physical operations remain disabled until the Linux binding tests pass."""
from .model import Unsafe


def resolve(ref):
    raise Unsafe("Physical intake pending")


def inspect_use(device):
    raise Unsafe("Physical intake pending")


def prepare(plan, commands):
    raise Unsafe("Physical order disabled")
