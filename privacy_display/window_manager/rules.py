"""App rule matching (pure). Rule = {"match": "<substring>", "action": "on" | "exclude"}.
Matched case-insensitively against WM_CLASS instance, class and window title.
'exclude' wins over 'on' when both match."""


def evaluate(rules, win):
    """win = (instance, cls, title) or None. Returns (want_on, excluded)."""
    if not win:
        return False, False
    hay = " ".join(x.lower() for x in win if x)
    on = excl = False
    for r in rules:
        m = str(r.get("match", "")).strip().lower()
        if m and m in hay:
            if r.get("action") == "exclude": excl = True
            elif r.get("action") == "on": on = True
    return on, excl
