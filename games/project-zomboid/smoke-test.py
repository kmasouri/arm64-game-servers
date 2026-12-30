"""Check both published UDP ports of the running local Project Zomboid server."""

import socket
import subprocess
import time
from pathlib import Path


def query(port, packet):
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
        sock.settimeout(5)
        sock.connect(("127.0.0.1", port))
        try:
            sock.send(packet)
            reply = sock.recv(4096)
            # Steam may request that we echo a four-byte challenge first.
            if reply.startswith(b"\xff\xff\xff\xffA") and len(reply) == 9:
                sock.send(packet + reply[5:])
                reply = sock.recv(4096)
            return reply
        except OSError as error:
            raise SystemExit(f"UDP {port} failed ({error}). Wait for SERVER STARTED.") from error


def main():
    ports = subprocess.check_output(
        ["docker", "compose", "exec", "-T", "project-zomboid", "printenv", "PZ_PORT", "PZ_UDP_PORT"],
        cwd=Path(__file__).parent,
    )
    steam, direct = map(int, ports.splitlines())

    info = query(steam, b"\xff\xff\xff\xffTSource Engine Query\x00")
    if not info.startswith(b"\xff\xff\xff\xffI") or b"\x00zomboid\x00" not in info:
        raise SystemExit(f"UDP {steam} did not return Project Zomboid server info")
    name = info[6:].split(b"\x00", 1)[0].decode(errors="replace")
    print(f"UDP {steam} Steam query passed for {name}")

    # RakNet unconnected ping. The pong echoes the timestamp and offline magic.
    stamp = (time.time_ns() // 1_000_000).to_bytes(8, "big")
    magic = bytes.fromhex("00ffff00fefefefefdfdfdfd12345678")
    pong = query(direct, b"\x01" + stamp + magic + (1).to_bytes(8, "big"))
    if not pong.startswith(b"\x1c" + stamp) or pong[17:33] != magic:
        raise SystemExit(f"UDP {direct} did not return a matching RakNet pong")
    print(f"UDP {direct} RakNet ping passed")


if __name__ == "__main__":
    main()
