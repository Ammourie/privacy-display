"""Owner-guard decision logic (pure). Locks when a non-owner face persists; unlocks only when the
owner is seen alone (nobody walking away can unlock it), or by the hidden combo (handled elsewhere)."""


class Guard:
    def __init__(self, activate_delay=0.5, restore_delay=3.0, grace=1.5, absent_delay=2.0):
        self.activate_delay, self.restore_delay, self.grace = activate_delay, restore_delay, grace
        self.absent_delay = absent_delay      # nobody in view (or camera covered) for this long also locks
        self._a_first = None
        self.locked = False
        self._u_first = self._u_last = self._o_first = None

    def reset(self):
        self.locked = False
        self._u_first = self._u_last = self._o_first = self._a_first = None

    def update(self, now, unknown: bool, owner: bool, absent: bool = False) -> bool:
        if absent:
            if self._a_first is None: self._a_first = now
            if not self.locked and now - self._a_first >= self.absent_delay:
                self.locked = True
            self._o_first = None
            return self.locked
        self._a_first = None
        if unknown:
            if self._u_first is None: self._u_first = now
            self._u_last = now
            self._o_first = None
            if not self.locked and now - self._u_first >= self.activate_delay:
                self.locked = True
        else:
            if self._u_first is not None and now - self._u_last > self.grace and not self.locked:
                self._u_first = None
            if self.locked:
                if owner:
                    if self._o_first is None: self._o_first = now
                    if now - self._o_first >= self.restore_delay:
                        self.reset()
                else:
                    self._o_first = None
        return self.locked
