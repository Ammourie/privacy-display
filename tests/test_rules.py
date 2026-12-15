from privacy_display.window_manager.rules import evaluate
R = [{"match": "firefox", "action": "on"}, {"match": "keepassxc", "action": "on"},
     {"match": "vlc", "action": "exclude"}]

def test_on_rule():          assert evaluate(R, ("Navigator", "Firefox", "x")) == (True, False)
def test_title_match():      assert evaluate(R, ("a", "b", "KeePassXC - db")) == (True, False)
def test_exclude():          assert evaluate(R, ("vlc", "vlc", "movie")) == (False, True)
def test_none():             assert evaluate(R, None) == (False, False)
def test_empty_match_ignored(): assert evaluate([{"match": "", "action": "on"}], ("a","b","c")) == (False, False)
