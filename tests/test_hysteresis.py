from privacy_display.detection.hysteresis import Hysteresis

def run(h, seq, step=0.5):
    out, t = [], 0.0
    for x in seq:
        out.append(h.update(t, x)); t += step
    return out

def test_activates_after_delay_only():
    h = Hysteresis(1.0, 4.0)
    assert run(h, [1,1,1,1]) == [False, False, True, True]

def test_single_blip_ignored():
    h = Hysteresis(1.0, 4.0)
    assert not any(run(h, [1,0,0,0,0,0,0]))

def test_dropout_does_not_break_run():
    h = Hysteresis(1.0, 4.0)
    assert run(h, [1,0,1,1])[-1] is True

def test_restore_only_after_delay_and_no_flapping():
    h = Hysteresis(0.5, 2.0)
    r = run(h, [1,1,1] + [0]*3 + [1] + [0]*6)
    assert r[2] is True and r[5] is True      # still on during short gap
    assert r[-1] is False                      # restored eventually
