"""One order. Run the approved sample, layout and long step, then assess."""
from . import device, health, media
from .assessment import assess
from .model import Unsafe


def execute(plan, target, commands):
    log = commands.log
    length = plan.device.capacity_bytes
    done, verified, settled, uncertain = 0, False, True, False
    observations = [plan.initial_health]

    def checkpoint(phase):
        commands.begin(phase.capitalize() + " health", f"{done:,} / {length:,} long bytes")
        current = health.observe(plan.device, phase, len(observations), commands)
        observations.append(current)

    with commands.controls():
        try:
            if plan.layout:
                raise Unsafe("Layout handling pending")
            commands.begin("Write and compare sample", "No sample confirmed", "Skip sample")
            media.sample(target, plan.sample, commands)
            verified = True
            first_skip = True
            while done < length and not commands.end:
                commands.begin("Full " + plan.order.mode, f"{done:,} / {length:,}",
                               "Defer long pass" if first_skip else "Omit remaining long pass")
                done, reply = media.transfer(target, (done, length), plan.order.mode, commands)
                commands.poll(settled=True)
                if commands.end:
                    break
                if commands.skip and done < length:
                    if not first_skip:
                        break
                    first_skip = False
                    checkpoint("return")
                elif reply.code or done != length:
                    raise OSError("Transfer failed or ended early")
        except (Unsafe, OSError) as exc:
            settled = not isinstance(exc, Unsafe)
            uncertain = True
            log.say(f"  Stopped — {exc}", "error")
        checkpoint("final")
    result = assess(verified=verified, confirmed=done, requested=length,
                    observations=observations, continued=plan.order.continued_without_health,
                    settled=settled, uncertain=uncertain)
    log.heading("Assessment")
    log.say(f"  Long {plan.order.mode}   {done:,} / {length:,} bytes")
    log.say(f"  Sample       {plan.sample}   {'verified' if verified else 'unconfirmed'}")
    return result
