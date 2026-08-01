# Sensors as separate processes (rehax)

The game (`src/game_server.py` + `web/`) picks **one source at a time**. The
built-in **Simulator** is always available and is the default. Each real sensor
is its own process under `rehax/sensors/`; run it in another terminal and it
appears in the source dropdown, exactly like plugging in a device. There is no
"fused"/merged stream — you select whichever single source you want.

## How it works

```
  game (src/game_server.py)  ── auto-starts ──►  hub  (python -m rehax.hub, port 5570)
        │                                          ▲
        │ built-in Simulator (default)             │ raw.<id>
        │                                          │
        └── or subscribe raw.<id> ◄──────── sensor processes you run:
                                             python -m rehax.sensors.kinect   -> raw.kinect-01
                                             python -m rehax.sensors.webcam    -> raw.webcam-01
                                             ...
```

* Start the game — it uses the built-in simulator and silently starts the bus
  hub so sensors can connect.
* Start a sensor process — it publishes `raw.<id>`; the game's dropdown lists it
  within ~1.5 s; pick it to use that sensor.
* Real sensors publish **nothing when no body is in view**, so selecting one with
  no one in front of it shows no motion and no coordinates (no phantom data).
* Stop a sensor's terminal and it drops out of the dropdown.

The message bus is pure standard library — nothing to `pip install` for the
plumbing. The `rehax/fusion/` module still exists if you ever want to merge
multiple sensors, but it is **not** used by default.

## Run it

Install (only what your sensors need):

```powershell
pip install numpy opencv-python        # the app + the built-in simulator
pip install mediapipe                  # only for a real webcam (rehax.sensors.webcam)
# pykinect2 + Kinect SDK               # only for a real Kinect (rehax.sensors.kinect)
```

**Just the game (built-in simulator):**

```powershell
cd C:\Users\bunny\Desktop\KINECT-FRONT END SOURECE\RehabilitationSystem
python src\game_server.py              # opens http://localhost:8765 ; source = Simulator
```

**Add a real sensor** — run it in another terminal; it appears in the dropdown:

```powershell
python -m rehax.sensors.kinect         # -> "Kinect V2 (rehax)"  (turns the Kinect on)
python -m rehax.sensors.webcam         # -> "Webcam (rehax)"     (turns the camera on)
python -m rehax.sensors.laptop         # -> "Laptop Webcam (rehax)"
python -m rehax.sensors.insta360       # -> "Insta360 (rehax)"
```

Each sensor lives in its own folder (`rehax/sensors/<name>/server.py`) — that is
the file to edit for that device.

## Selecting a source

The dropdown (top-right of the web app) always lists **Simulator (built-in)** and
any sensor whose process is currently running. Selecting one switches the live
tracking and games to that source immediately.

## Environment knobs

* `REHAB_SOURCE=simulated` (default) — the only built-in source. `kinect` or
  `raw.<id>` starts directly on that sensor's bus topic (its process must be running).
* `REHAX_HUB=host:port` — where the hub is (default `127.0.0.1:5570`); set this to
  another machine's address if sensors run on a different PC.
* `REHAX_AUTOSTART=0` — do not auto-start the hub; run `python -m rehax.hub`
  yourself.

## Kinect is fully separated

Kinect is no longer built into the game. `rehax/sensors/kinect/` runs the proven
`src/kinect_reader.py` driver (body lock-on, smoothing, dropout handling) and
publishes `raw.kinect-01` on the bus — exactly like the webcam. Run
`python -m rehax.sensors.kinect` and select **Kinect V2 (rehax)** in the dropdown.

## Known gap

The bus frame carries joint positions only, not head-orientation quaternions, so
the **Neck Rotation** exercise (which needs head yaw) has no orientation source
right now. All other exercises and games work from any sensor. Passing orientation
would need an optional field added to the skeleton schema.
