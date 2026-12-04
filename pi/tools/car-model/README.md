# Car model for the Car page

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

The cut is by region and surface direction (the model is one merged mesh). The numbers at the
top of `convert3ds.py` are tuned for this model; for another one (a LIDAR scan of the car, say),
adjust them and check the result with the side, top and back previews.
