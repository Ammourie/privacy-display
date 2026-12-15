from privacy_display.privacy.state import PrivacyState
from privacy_display import config

def test_auto_and_exclude():
    s = PrivacyState(); assert not s.active
    s.set_source("camera", True); assert s.active
    s.excluded = True; assert not s.active
    s.manual = True; assert s.active          # manual beats exclusion

def test_panic_blocks_everything():
    s = PrivacyState(manual=True); s.panic = True
    assert not s.active

def test_opacity_clamped():
    c = config.Config(opacity=5, pattern="bad").sanitize()
    assert c.opacity == config.MAX_OPACITY and c.pattern == "solid"
