"""Debounce 'extra face present' into a stable on/off privacy decision. Pure logic."""


class Hysteresis:
    def __init__(self, activate_delay=1.0, restore_delay=4.0, grace=1.5):
        self.activate_delay, self.restore_delay, self.grace = activate_delay, restore_delay, grace
        self.active = False
        self._first = None   # start of current continuous "extra face" run
        self._last = None    # last time an extra face was seen

    def update(self, now: float, extra_present: bool) -> bool:
        if extra_present:
            if self._first is None:
                self._first = now
            self._last = now
            if not self.active and now - self._first >= self.activate_delay:
                self.active = True
        else:
            # short dropouts (missed detections) do not break the run
            if self._first is not None and now - self._last > self.grace and not self.active:
                self._first = None
            if self.active and now - self._last >= self.restore_delay:
                self.active = False
                self._first = None
        return self.active
