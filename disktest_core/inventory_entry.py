"""Resolve advisory invocation scope before the provider/selector owner loads.

The request event is present even when no provider is requested. A selected
provider still crosses its original independent custody and safety boundary.
"""
import os


def show_advisory(config, runner, ui, *, human_terminal):
    """Common invocation prelude after journal establishment, before selection."""
    requested = config.inventory_mode
    effective = requested
    if requested == "auto":
        effective = ("custom" if config.inventory_origin == "launcher configured provider" and config.inventory_argv
                     else "adaptive") if config.interactive and not config.device and human_terminal else "none"
    if os.environ.get("DISKTEST_ADVISORY_NESTED") == "1":
        effective = "none"
    ui.event("inventory.request", {"requested": requested, "effective": effective, "origin": config.inventory_origin,
             "timeout_seconds_per_route": config.inventory_timeout,
             "simulated": bool(runner.simulated), "authorization": False,
             "adaptive_custom_shared_custody": True}, "debug")
    if effective == "none":
        if requested == "none" and config.interactive and human_terminal:
            ui.text("Advisory inventory disabled. Independent target selection and validation still apply.", role="secondary")
        return
    from . import startup_inventory
    return startup_inventory.run_advisory(config, runner, ui, effective=effective,
                                         human_terminal=human_terminal)
