# Car model for the Car page

**In use:** DMI's Escape Hybrid, cut by `convert3ds.py` with its outline defaults (refine them in
the outline editor, below). **Alternative:** `build_car.py` builds from the "2008 Ford Escape XLT"
(ActsOfDoge, Sketchfab Standard licence) split into named parts in Blender (`door_fl`,
`door_fr`, `door_rl`, `door_rr`, `hood`, `liftgate`; the driver's side is Blender's -X), with the
DMI cabin inside, thickness and jambs added. Tried and working, but the XLT's panel lines are
less well drawn, so the DMI cut is the one used.

The Car page (plan §14) animates a 3D Escape Hybrid: doors, liftgate and hood swing open, tyres
turn amber when low. `convert3ds.py` cuts a `.3ds` model into those parts, with hinges, and
writes a small part file the shell loads at runtime.

**The model is not in this repo and must not be committed.** The one in use is DMI's "Ford
Escape Hybrid 2008" (as re-uploaded to Sketchfab); its readme forbids redistribution without
permission. Keep it, and the converted file, on your own machines and the Pi only.

```
python3 -I convert3ds.py "Ford Escape Hybrid 2008.3ds" escape.carparts
scp escape.carparts escapi@<pi>:/data/escapi/car/escape.carparts
```

The shell reads `/data/escapi/car/escape.carparts` (`--car FILE` to change). Without it, the Car
page shows a stand-in car built from boxes.

## Colours

The model's own material colours are dull placeholders, so the converter paints it: Ice Blue
Metallic body (the Escape Hybrid colour), chrome grille, grey trim, dark glass. Match your car with
`--paint "#rrggbb"`; the other colours are in `PALETTE` in `convert3ds.py`.

## Adjusting the cuts

The model is one merged mesh with no panel gaps, so the moving parts are cut along outlines in
three views. Each face is cut in the view it faces: sideways (Side tab: doors, and where the
liftgate and hood wrap round), rearwards (Back tab: liftgate), upwards (Top tab: hood, and the
tops of the liftgate and doors), forwards (the hood's lip, by its side outline). To move them, on any computer with Python 3 (Windows included):

```
python -I outline_editor.py "Ford Escape Hybrid 2008.3ds" editor.html
```

Open `editor.html` in a browser: drag the points onto the real seams (double-click a line to add
a point, right-click a point to remove it), then **Save outlines** to download `outlines.json`.
Then cut with it:

```
python -I convert3ds.py "Ford Escape Hybrid 2008.3ds" escape.carparts outlines.json
```

Run the editor again with `outlines.json` as a third argument to keep adjusting from where you
left off. The editor page contains a picture of the model: keep it off the repo too.

The editor has a tab for each view, and a 3D panel (bottom right; drag its title bar to move it)
that recuts the model as you drag: spin it, zoom it, tick **open parts** to swing every part on
its hinge, or **paint colours** to see it painted. For another model (a LIDAR scan of the car, say), the
facing limits at the top of `convert3ds.py` may need adjusting too.
