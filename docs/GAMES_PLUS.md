# Games Plus — 15 new games (separate from the original 12)

Added in `web/games_plus.js`. Each Plus game has its **own visual language**
(constellation, theatre curtains, radar, ice rink, rocket pad, zipper track…).
They are not emoji reskins of the original 12.

## Avatar policy

| Keep avatar? | Games |
|---|---|
| **No mannequin** | All 15 Plus games — feedback is arc meters, shields, radar, hands-only, etc. |
| Squats / jumps | Duck & Cover uses a **shield height bar**; Launch Pad uses rocket thrust — no bad squat avatar |

## Motion + reports

- `src/motion_features.py` logs jump/crouch edges, holds, grasp, overhead into `frame_log`
- Each Plus game exposes `metrics()` → sent on session stop
- Doctor reports include game task metrics **and** engine-validated ROM / path / sway
- Path / sway / gesture counts are computed from the joint log (not client-faked)

## Run

```powershell
python src\game_server.py
```

Open http://localhost:8765 → Games (tagged `· Plus`).
