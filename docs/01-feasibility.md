# Phase 1 – Feasibility report (inspected 2026-12-14)

## Environment (measured)
| Item | Finding |
|---|---|
| OS | Linux Mint 22.3 (Ubuntu 24.04 base), Cinnamon 6.6.9, Python 3.12.3 |
| Session | **X11** (`XDG_SESSION_TYPE=x11`, `DISPLAY=:0`). Compositor = Muffin (inside `cinnamon`). |
| Displays | eDP 1920x1080 (primary), HDMI-A-0 disconnected |
| GPU | AMD Cezanne iGPU drives display. **NVIDIA RTX 3050 present but driver NOT loaded** (`nvidia-smi` fails). |
| Webcam | `/dev/video0`, `/dev/video1`; ACL grants user rw; open test OK. `v4l2-ctl` not installed. |
| Python libs | `gi` (GTK3 typelib only), `python-xlib` OK. **Missing:** cv2, numpy, mediapipe, onnxruntime |
| System pkgs | **Missing `gir1.2-gtk-4.0`** (GTK4 cannot be imported), `python3-venv`. Have AppIndicator (Ayatana), xdotool, wmctrl, xprop |

## Blockers needing the user (no sudo available to the agent)
1. `sudo apt install gir1.2-gtk-4.0 python3-venv python3-opencv python3-numpy` – GTK4 UI cannot run without the typelib.
2. NVIDIA driver is not active. Not needed: face detection at 5–10 fps runs fine on CPU, so GPU acceleration is **not** used (spec: only when measurably beneficial).

## What is real vs simulated
- **Real:** dimming/blur-less dark overlay, pattern overlay, webcam multi-face detection, app-based rules, hotkeys.
- **Simulated:** anything resembling Samsung's privacy display. Hardware viewing-angle restriction does not exist on this laptop's OLED panel; no software can do it. Overlay only reduces legibility for everyone (including the user) – honest label in UI: "Software privacy filter".
- **Not possible:** true background blur of live screen content without capturing the screen (would conflict with "do not capture screen content"). Blur is therefore **not implemented**; substituted by pattern overlay (noise / line grid) which obscures at an angle/distance.
- Face detection **cannot** determine gaze/reading. Feature = "additional face present" only; optional head-pose-free heuristic is labelled as approximate.

## X11 vs Wayland
- X11 (current, fully supported): override-redirect click-through overlay windows via XShape empty input region, per-monitor via XRandR, active window via `_NET_ACTIVE_WINDOW` + `WM_CLASS`, global hotkeys via Cinnamon custom keybindings (gsettings) calling `privacyctl toggle`.
- Wayland: Cinnamon's Wayland session is experimental; no stable global overlay/active-window API. Unsupported; app detects and shows a notice instead of failing silently.

## Key design decisions
- **Overlay in separate process** (`privacy-overlay`) that is click-through (input region empty) so it cannot block shortcuts, and exits when parent dies (PR_SET_PDEATHSIG) and on SIGTERM/hotkey → desktop is always recoverable. Overlay has a max-lifetime watchdog option.
- Hotkeys via Cinnamon keybindings → `privacyctl` CLI over a Unix socket, so hotkeys work even if the GUI is closed; emergency shortcut `privacyctl panic` kills overlays directly with no daemon needed.
- Camera loop: OpenCV + YuNet (cv2.FaceDetectorYN, ONNX model, ~230KB, CPU) – avoids heavy MediaPipe; configurable interval, hysteresis (N-of-M frames), activation delay and restore delay; camera released when monitoring is off.
- Tray: Ayatana AppIndicator is GTK3 – cannot share a process with GTK4. Tray runs as a small separate GTK3 process talking to the daemon via the same socket.
