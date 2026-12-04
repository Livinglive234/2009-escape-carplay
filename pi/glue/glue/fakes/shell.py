"""A text stand-in for the Qt shell: connects to glue's shell socket like the real one.

    python3 -m glue.fakes.shell /tmp/glue-sim

Commands: ready, boot (Ford boot done), sync on|off, tap (SYNC-screen button),
button <name> (factory, home, carplay, phones, music, send-to-sync, back-to-pi...),
phone <action> [address] (connect, forget, disconnect, pair, inrange), quit
"""

import asyncio
import json
import os
import sys


async def main(run_dir: str) -> None:
    path = os.path.join(run_dir, "shell.sock")
    while True:
        try:
            reader, writer = await asyncio.open_unix_connection(path)
            break
        except OSError:
            await asyncio.sleep(0.5)
    send = lambda **m: writer.write((json.dumps(m) + "\n").encode())
    send(t="hello", v=1)
    print("connected to glue; type ready, boot, sync on|off, tap, button <name>, phone <action>")

    async def show():
        while line := await reader.readline():
            print(f"[glue] {line.decode().strip()}")
        print("glue closed the connection")
        os._exit(0)

    async def typed():
        loop = asyncio.get_running_loop()
        while line := await loop.run_in_executor(None, sys.stdin.readline):
            w = line.split()
            match w:
                case ["ready"]: send(t="ready")
                case ["boot"]: send(t="ford-boot-done")
                case ["sync", on]: send(t="sync-screen", on=on == "on")
                case ["tap"]: send(t="sync-button")
                case ["button", name]: send(t="button", name=name)
                case ["phone", action, *addr]:
                    send(t="phone", action=action, **({"address": addr[0]} if addr else {}))
                case ["quit"]: os._exit(0)
                case []: pass
                case _: print("?")

    await asyncio.gather(show(), typed())


if __name__ == "__main__":
    asyncio.run(main(sys.argv[1] if len(sys.argv) > 1 else "/tmp/glue-sim"))
