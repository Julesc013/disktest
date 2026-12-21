"""Interleave eight full-size symbolic sessions. No sleeps and no devices."""
from heapq import heappop, heappush
import json
from time import monotonic, process_time

from .test_workshop_drives import CASES, example

CHECKPOINT = 1 << 30
# Deliberately varied service rates for the simulated controllers in bytes/s.
# These are test inputs. No estimate of real disk performance is implied.
RATES = (80, 100, 120, 60, 90, 75, 140, 160)


def batch():
    start, cpu = monotonic(), process_time()
    tasks, active, completed = [], [], []
    for index, row in enumerate(CASES):
        b = example(row, checkpoint=CHECKPOINT)
        tasks.append(b)
        heappush(active, (0, index))
    while active:
        now, index = heappop(active)
        b = tasks[index]
        b.now = now
        s = b.session
        op = b.step()
        if op == "review":
            target = b.target
            spans = b.spans(s.plan.surface)
            last = 0
            for lo, hi in spans:
                assert lo == last and lo < hi and (hi-lo)*target.logical <= CHECKPOINT
                last = hi
            assert last == target.blocks and not s.gaps() and s.decision().complete
            assert s.surface.proof != "written" or s.surface.coverage.count("persisted") == last
            assert b.calls[-1][0] == "post"
            completed.append(dict(case=index+1, seconds=now, checkpoints=len(spans),
                                  principal_bytes=target.blocks*target.logical, result=s.decision().grade))
        else:
            assert op != "wait", (index, b.events[-8:])
            duration = 1
            if op == s.plan.surface:
                lo, hi = b.calls[-1][1]
                rate = RATES[index]*1000000
                duration = ((hi-lo)*b.target.logical+rate-1)//rate
            heappush(active, (now+duration, index))
    return dict(simulated=completed, elapsed=monotonic()-start, cpu=process_time()-cpu)


if __name__ == "__main__":
    print(json.dumps(batch(), sort_keys=True))
