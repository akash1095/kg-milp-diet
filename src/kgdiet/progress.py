"""Optional progress bar. With ``tqdm`` installed and a terminal attached it shows a bar; otherwise (no tqdm, or output piped
to a log file) it prints a line every ``every`` steps, so logs stay readable. Install the bar with ``pip install tqdm``."""
from __future__ import annotations

import time


class _Lines:
    def __init__(self, total: int, desc: str, every: int) -> None:
        self.total, self.desc, self.every, self.n, self.t0 = total, desc, every, 0, time.time()

    def update(self, k: int = 1) -> None:
        self.n += k
        if self.n % self.every == 0 or self.n == self.total:
            s = int(time.time() - self.t0)
            print(f"  {self.desc}: {self.n}/{self.total} ({s // 60} min {s % 60:02d} s)", flush=True)

    def set_postfix(self, **_kw) -> None:
        pass

    def close(self) -> None:
        pass


def progress(total: int, desc: str, unit: str = "run", every: int = 50):
    """Object with ``update(k)``, ``set_postfix(**kw)`` and ``close()``."""
    try:
        from tqdm import tqdm
    except ImportError:
        return _Lines(total, desc, every)
    bar = tqdm(total=total, desc=desc, unit=unit, dynamic_ncols=True, disable=None)   # disable=None: off when not a terminal
    return _Lines(total, desc, every) if bar.disable else bar
