from privacy_display.detection.guard import Guard

def run(g, seq, step=0.5):
    out, t = [], 0.0
    for unknown, owner in seq:
        out.append(g.update(t, unknown, owner)); t += step
    return out

def test_locks_on_persistent_stranger():
    assert run(Guard(0.5, 3), [(1,0)]*3) == [False, True, True]

def test_stranger_leaving_does_not_unlock():
    r = run(Guard(0.5, 3), [(1,0)]*3 + [(0,0)]*20)
    assert r[-1] is True                      # nobody there: stays locked

def test_owner_alone_unlocks_after_delay():
    r = run(Guard(0.5, 3), [(1,0)]*3 + [(0,1)]*8)
    assert r[3] is True and r[-1] is False

def test_owner_with_stranger_stays_locked():
    assert run(Guard(0.5, 3), [(1,0)]*3 + [(1,1)]*20)[-1] is True

def test_blip_ignored():
    assert not any(run(Guard(0.5, 3), [(1,0)] + [(0,1)]*6))


def test_absent_locks_and_owner_unlocks():
    from privacy_display.detection.guard import Guard
    g = Guard(0.4, 2.0, absent_delay=2.0)
    assert not g.update(0, False, False, absent=True)
    assert not g.update(1.5, False, False, absent=True)
    assert g.update(2.1, False, False, absent=True)           # nobody in view for 2 s
    assert g.update(3, False, False, absent=True)              # stays locked
    assert g.update(4, False, True) and not g.update(6.5, False, True)   # owner alone 2 s -> unlock
