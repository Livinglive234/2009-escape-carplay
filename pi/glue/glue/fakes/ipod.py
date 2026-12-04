"""A text stand-in for the iPod client (SYNC's side): connects to glue's iPod socket.

    python3 -m glue.fakes.ipod /tmp/glue-sim

Prints each track glue sends (what SYNC would show). Commands: play, pause, toggle, next, prev
(SYNC's buttons), playing on|off (SYNC started/stopped iPod playback), quit.
"""

import asyncio
import json
import os
import sys


async def main(run_dir: str) -> None:
    path = os.path.join(run_dir, "ipod.sock")
    while True:
        try:
            reader, writer = await asyncio.open_unix_connection(path)
            break
        except OSError:
            await asyncio.sleep(0.5)
    send = lambda **m: writer.write((json.dumps(m) + "\n").encode())
    send(t="hello", v=1)
    print("connected to glue; type play, pause, toggle, next, prev, playing on|off, quit")

    async def show():
        while line := await reader.readline():
            msg = json.loads(line)
            if msg.get("t") == "track":
                state = "playing" if msg.get("playing") else "paused"
                print(f"[SYNC shows] {msg['title']} / {msg.get('artist', '')} ({state})")
            else:
                print(f"[glue] {msg}")
        print("glue closed the connection")
        os._exit(0)

    asyncio.get_running_loop().create_task(show())
    loop = asyncio.get_running_loop()
    while True:
        line = await loop.run_in_executor(None, sys.stdin.readline)
        if not line:
            break
        match line.split():
            case [("play" | "pause" | "toggle" | "next" | "prev") as key]:
                send(t="key", key=key)
            case ["playing", onoff]:
                send(t="sync", playing=onoff == "on")
            case ["quit"]:
                break
            case []:
                pass
            case _:
                print("?")
        await writer.drain()


if __name__ == "__main__":
    asyncio.run(main(sys.argv[1] if len(sys.argv) > 1 else "/tmp/glue-sim"))
