# Kitchen Bot

A small browser game. You drive a 3D chef robot along a 2D kitchen line, past the stations from the pantry to the serving belt.

**Play:** https://oglimmer.github.io/the-small-serving/

## Controls

- `←` / `→` or `A` / `D`: drive
- Touch: tap the left or right half of the screen

## Run locally

```sh
npm install
npm start          # http://127.0.0.1:8765
```

No build step. The page loads `three` from `node_modules/`, so it needs `npm install` first.

## Files

- `index.html`, `game.js`: the game (2D canvas kitchen + three.js robot on top)
- `assets/`: kitchen art, station art (`assets/stations/`), robot model (`robot.glb`)
- `tools/make_robot.py`: builds `assets/robot.glb` in Blender (`npm run model`)
- `tools/prep_art.py`: makes tileable wall art and cuts sprite sheets (`uv run --with pillow tools/prep_art.py ...`)

## Deploy

Each push to `master` deploys to GitHub Pages (`.github/workflows/pages.yml`).
