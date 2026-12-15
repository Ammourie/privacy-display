# Privacy Display for Linux (Cinnamon / X11)

Software screen-privacy filter inspired by Samsung's Privacy Display, with optional local webcam detection and per-app rules.

## What it really does (and doesn't)
| Feature | Status |
|---|---|
| Dark / pattern overlay (solid, lines, dots, noise), opacity ≤95%, all monitors, click-through | **Real** |
| Toggle shortcut + emergency-disable shortcut (work even if the GUI is closed) | **Real** |
| Webcam: turns privacy on when **2+ faces** are visible, with delays and anti-flapping | **Real** (face *presence* only) |
| App rules: turn on / exclude by window class or title | **Real** (X11) |
| Samsung-style viewing-angle restriction | **Impossible in software** – needs panel hardware. The overlay dims/obscures for *everyone*, including you |
| Blur of screen content | **Not implemented** – would require capturing the screen |
| "Is that person looking at/reading my screen?" | **Not possible** with face detection; not claimed |

## Owner guard (any face but yours locks the screen)
1. Webcam Detection → *Enroll my face* (or `privacyctl enroll`), alone in front of the camera, ~10 s. Only numeric embeddings are saved (`~/.config/privacy-display/owner.npy`, mode 0600); *Delete my face data* removes them.
2. Turn on *Lock for any face that is not mine*. When an unrecognised face persists ~0.5 s, the screen goes (almost) black and mouse+keyboard are grabbed.
3. Unlock: you are seen alone for a few seconds, **or** the hidden combo (default `Ctrl+Alt+Shift+F11` — change it: `privacyctl set unlock_combo=ctrl+alt+shift+f9`), **or** the time limit (`lockdown_max_minutes`, default 30). After a manual unlock the guard sleeps 10 min.
4. Last resort: Ctrl+Alt+F3 → `privacyctl unlock` (or `pkill -f privacy_display`). Killing the service always releases the grab.
Limits: recognition can fail in poor light (it may lock *you* — use the combo); a photo/video of you on a phone may fool a plain 2D recognizer; it is not a security boundary like a real lock screen — someone who can reach a TTY or power button is not stopped.

## Lock at login
With *Start automatically at login* on, the service starts with `--boot` and immediately shows a fully black lock screen (all monitors) with an **Unlock** button. Clicking it asks for your Linux login password (checked through PAM's `unix_chkpwd`, nothing stored). Toggle it with *Lock screen at login* in Startup & Performance or `privacyctl set lock_on_start=false`. The login lock has no timeout and no key-combo bypass, and the panic shortcut does not clear it. Recovery: Ctrl+Alt+F3 → `privacyctl unlock`. The face-guard lock uses the same black screen and password button, and also keeps its combo / timeout / owner-seen unlocks.

## Platform support
Linux only (X11, tested on Cinnamon 6.6 / Ubuntu-based). **Windows is not supported**: the overlay, window watcher, password check (PAM) and shortcuts rely on X11/Linux APIs, so there is no Windows release.

Models: YuNet (MIT) and SFace (Apache-2.0) from the OpenCV Zoo are bundled in `privacy_display/resources/`.

## Install
```
./install.sh --apt     # installs apt dependencies (asks for sudo) then installs for your user
./uninstall.sh
```
Then start **Privacy Display** from the menu. Enable *Start automatically at login* in *Startup & Performance*.

## Usage
* `Super+Shift+P` toggle, `Super+Shift+Esc` emergency disable (editable in Keyboard Shortcuts).
* CLI: `privacyctl on|off|toggle|status|panic`, `privacyctl set opacity=0.7 pattern=lines`.
* **If the screen is ever stuck dark:** press the emergency shortcut, or switch to a TTY (Ctrl+Alt+F3) and run `privacyctl panic` / `pkill -f privacy_display`. The overlay never takes input and exits when the service stops.

## Privacy
Webcam frames are processed in memory (OpenCV YuNet, CPU) and discarded. Nothing is recorded or sent. The camera is opened only while *Webcam monitoring* is on (camera light = indicator; the tray shows "● Webcam monitoring ACTIVE").

## Architecture
`daemon` (state, camera thread, window watcher, IPC socket) · `overlay` process (GTK4, stdin-controlled, dies with daemon, respawned if it crashes) · `ui` (GTK4) · `tray` (GTK3, separate process) · `privacyctl`. See `docs/`.

## X11 vs Wayland
Tested on X11 (Cinnamon 6.6). On Wayland there is no supported way to draw a click-through always-on-top overlay or read the focused window; the app shows a notice and those features don't work.

## Troubleshooting
* *Camera error / "camera-lost"*: close other apps using the webcam; check `ls -l /dev/video*`.
* *No tray icon*: ensure the Cinnamon "System Tray" applet/XApp status applet is in the panel.
* *Shortcut conflicts*: change them in Keyboard Shortcuts and press Apply.
* NVIDIA GPU is not used: detection runs at a few fps on CPU (~0.1% idle, brief spikes while sampling).
* Tests: `python3 -c "import tests.test_state"` etc. (pytest also works if installed).
