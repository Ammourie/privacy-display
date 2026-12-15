# Phase 2 – Architecture / plan
Processes (all talk to the daemon over `$XDG_RUNTIME_DIR/privacy-display.sock`, JSON lines):
- `daemon` (pure Python, no GUI toolkit): state machine, camera+detection thread, active-window watcher (python-xlib), config (JSON in ~/.config/privacy-display), spawns overlays.
- `overlay` (GTK4/X11, one per monitor, click-through, dies with daemon).
- `ui` (GTK4 dashboard + settings).
- `tray` (GTK3 + AyatanaAppIndicator3).
- `privacyctl` CLI (toggle/on/off/panic/status) – used by hotkeys.
Packages: privacy_display/{daemon,ipc,config,overlay,camera,detection,window_manager,shortcuts,ui,tray,system}.
Phases 3–8 as in the brief; each with pytest tests for pure logic (state machine, hysteresis, rule matching, config).
