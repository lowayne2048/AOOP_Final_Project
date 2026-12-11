"""V5 check with squeezed cut-ins counted (R1d-3c-2e)."""
import sys
from pathlib import Path as _Path
sys.path.insert(0, str(_Path(__file__).resolve().parent))
sys.path.insert(0, str(_Path(__file__).resolve().parents[2]))
from concurrent.futures import ProcessPoolExecutor
import v5_traffic as v5_check

def run(seed):
    import stall_queue
    count = [0]
    join = stall_queue.StallQueue.join
    def counted(self, member, *, cut_in=False):
        index = join(self, member, cut_in=cut_in)
        count[0] += cut_in and self.squeezed and index == 0
        return index
    stall_queue.StallQueue.join = counted
    result = v5_check.run(seed, 200, (290, 110))
    result["squeezes"] = count[0]
    return result

if __name__ == "__main__":
    with ProcessPoolExecutor(8) as ex:
        for r in ex.map(run, range(1, 9)):
            print(r, flush=True)
