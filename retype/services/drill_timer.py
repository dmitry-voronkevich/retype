"""Active typing time for a resumable Daily Drill."""
from time import monotonic


LIMIT_SECONDS = 900.0
IDLE_SECONDS = 30.0


class DrillTimer:
    def __init__(self, elapsed=0, clock=monotonic):
        self.clock = clock
        self.elapsed = min(LIMIT_SECONDS, max(0.0, float(elapsed)))
        self._since = None
        self._last_input = None
        self.paused = False

    def _accrue(self, now):
        if self._since is not None:
            end = min(now, self._last_input + IDLE_SECONDS)
            self.elapsed = min(LIMIT_SECONDS,
                               self.elapsed + max(0.0, end - self._since))
            self._since = end
            if now >= self._last_input + IDLE_SECONDS or self.finished:
                self._since = None
        return self.elapsed

    @property
    def active(self):
        return self._since is not None

    @property
    def finished(self):
        return self.elapsed >= LIMIT_SECONDS

    def tick(self):
        return self._accrue(self.clock())

    def input(self):
        now = self.clock()
        self._accrue(now)
        if self.paused or self.finished:
            return False
        if self._since is None:
            self._since = now
        self._last_input = now
        return True

    def pause(self):
        self.tick()
        self._since = None
        self.paused = True

    def resume(self):
        self.paused = False

    def focus_lost(self):
        self.tick()
        self._since = None
