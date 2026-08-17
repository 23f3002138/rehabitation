# Legacy — not part of the running application

Nothing in this folder is loaded, imported, or served by the app. It is kept
for reference only.

Why it was moved: these files actively mislead anyone reading the repository.
`play.html` pulls Phaser 3 and Three.js from a CDN and looks like the game
engine — it is not; the live suite is plain Canvas 2D in `web/games.js`.
`main.py` is a 1,100-line Tkinter application that appears to be the entry
point — it is not; the entry point is `src/game_server.py`.

Verified unreferenced at the time of the move (see `docs/GAMES.md`):

| File | Was | Superseded by |
|---|---|---|
| `play.html` / `play.js` | separate Phaser/Three.js arcade page | `web/index.html` + `web/games.js` |
| `games3d.js` | abandoned 2.5D Three.js experiment | never wired up |
| `main.py` | Tkinter desktop GUI | `src/game_server.py` (browser app) |
| `game_controller.py` | helper for the Tkinter GUI | — |

To restore any of these, move the file back and re-add its reference.
