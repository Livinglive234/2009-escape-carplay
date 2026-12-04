# glue

The Pi's glue service: the state machine that decides what the panel shows, where the audio
goes and what the USB router does. Design: [docs/pi-software.md](../../docs/pi-software.md).

So far: `glue/state.py` (pure logic, no I/O) with its tests, and a hand-driven simulator. The
links to the I/O node, gateway, FastCarPlay, shell and ipod client come next.

Python 3.11+, no dependencies.

```bash
python3 -m unittest            # run the tests
python3 -m glue.sim            # type events, see the commands
```
