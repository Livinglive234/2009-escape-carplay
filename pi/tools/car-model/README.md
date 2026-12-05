# Car model for the Car page

**In use:** DMI's Escape Hybrid, first cut by `convert3ds.py`, then split and named by hand in
Blender (`dmi-cut.blend`) and built with `build_car.py --own-cabin` (naming rules below).
**Alternative:** `build_car.py` without `--own-cabin` builds from the "2008 Ford Escape XLT"
(ActsOfDoge, Sketchfab Standard license) split in Blender, with the DMI cabin inside and
thickness and jambs added; it works, but the XLT's panel lines are less well drawn.

The Car page (plan §14) animates a 3D Escape Hybrid: doors, liftgate and hood swing open, tires
turn amber when low (see plan §14 for everything the page does). `convert3ds.py` cuts a `.3ds` model into those parts, with hinges, and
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

## Blender: building from your own split

Export the `.blend` as glTF (`.glb`), then:

```
python3 -I build_car.py dmi-cut.glb escape.carparts --own-cabin
```

Units (cm or m) are detected. The driver's side is Blender's -X. Blender's `.001` suffixes are
dropped. Objects are recognized by name (any case):

| Object name | Part |
|---|---|
| `door_fl`, `door_fr`, `door_rl`, `door_rr`, `hood`, `liftgate` | Moving panels; hinges found from the geometry |
| `glass` or `liftgate_glass` | Liftgate flip-up glass, hinged at its top edge, rides on the liftgate |
| `tire_fl`, `tire_fr`, `tire_rl`, `tire_rr` | Tires (the rubber turns amber when low; rims kept in them stay dark) |
| `<part>_...` (e.g. `liftgate_glass_hinge`, `liftgate_brake_lamp`) | Rides with that part |
| `beam_l`/`_r`, `parking_l`/`_r`, `signal_l`/`_r`, `fog_l`/`_r` | Front lamps; pivot on their front face |
| `brake_l`/`_r`, `reverse_l`/`_r` | Rear lenses (`reverse_*` get the clear `ReverseLens` color) |
| `*_lamp`, `*_lamp_l`, `*_lamp_r` | Bulbs: only these light up at the rear, not the lenses round them |
| `map_lamp_l`/`_r`, `passenger_dome_lamp`, `trunk_dome_lamp` (names with map, dome, cargo or trunk) | Interior lamps |
| `beam_l_ring`/`_circ`, `beam_r_ring`/`_circ` | Markers for where each headlight beam leaves the lamp (not drawn) |
| `moonroof` | Glass |
| `REF_...` | Ignored (reference objects for tracing, e.g. `REF_xlt_tail_l`) |
| anything else | Body |

Colors come from material names, in English: `Body` (the paint), `Glass`, `RearGlass`,
`Headlight`, `HeadlightLens`, `AmberLens`, `TailLight`, `BrakeLight`, `ReverseLens`, `Tire`,
`Wheel`, `Interior`, `Seat`, `BlackPlastic` and others in `PALETTE`. The DMI model's original
French names are translated on load (`convert3ds.DMI_NAMES`).

## Colors

The model's own material colors are dull placeholders, so the converter paints it: Ice Blue
Metallic body (the Escape Hybrid color), chrome grille, gray trim, dark glass. Match your car with
`--paint "#rrggbb"`; the other colors are in `PALETTE` in `convert3ds.py`.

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
its hinge, or **paint colors** to see it painted. For another model (a LIDAR scan of the car, say), the
facing limits at the top of `convert3ds.py` may need adjusting too.
