"""Optional progress bar. With ``tqdm`` installed and a terminal attached it shows a bar; otherwise (no tqdm, or output piped
to a log file) it prints a line every ``every`` steps, so logs stay readable. Install the bar with ``pip install tqdm``.

If stdout/stderr are piped (e.g. through ``tee`` to also save a log, as ``run_v6_all.sh`` does) but a controlling
terminal is still attached, the bar is written directly to ``/dev/tty`` so it keeps rendering on screen instead of
silently falling back to periodic text lines."""
from __future__ import annotations

import time


def _tty_stream():
    """Return a writable handle to the controlling terminal, or ``None`` if there isn't one."""
    try:
        stream = open("/dev/tty", "w")  # noqa: SIM115 - kept open for the life of the progress bar
    except OSError:
        return None
    return stream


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
    if not bar.disable:
        return bar
    bar.close()

    # stdout/stderr aren't terminals (e.g. piped through `tee`); try rendering straight to the
    # controlling terminal instead of silently dropping to text lines.
    tty = _tty_stream()
    if tty is not None:
        return tqdm(total=total, desc=desc, unit=unit, dynamic_ncols=True, file=tty, disable=False)
    return _Lines(total, desc, every)
