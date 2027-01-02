"""Check both published UDP ports of a running Project Zomboid server."""

import argparse

import socket
import subprocess
import time
from pathlib import Path


def query(port, packet, host="127.0.0.1"):
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
        sock.settimeout(5)
        sock.connect((host, port))
        try:
            sock.send(packet)
            reply = sock.recv(4096)
            # Steam may request that we echo a four-byte challenge first.
            if reply.startswith(b"\xff\xff\xff\xffA") and len(reply) == 9:
                sock.send(packet + reply[5:])
                reply = sock.recv(4096)
            return reply
        except OSError as error:
            raise SystemExit(f"{host}:{port}/udp failed ({error}). Wait for SERVER STARTED.") from error


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--ports", nargs=2, type=int, metavar=("STEAM", "DIRECT"))
    args = parser.parse_args()
    if args.ports:
        steam, direct = args.ports
    else:
        ports = subprocess.check_output(
            ["docker", "compose", "exec", "-T", "project-zomboid", "printenv", "PZ_PORT", "PZ_UDP_PORT"],
            cwd=Path(__file__).parent,
        )
        steam, direct = map(int, ports.splitlines())

    info = query(steam, b"\xff\xff\xff\xffTSource Engine Query\x00", host=args.host)
    if not info.startswith(b"\xff\xff\xff\xffI") or b"\x00zomboid\x00" not in info:
        raise SystemExit(f"UDP {steam} did not return Project Zomboid server info")
    name = info[6:].split(b"\x00", 1)[0].decode(errors="replace")
    print(f"UDP {steam} Steam query passed for {name}")

    # RakNet unconnected ping. The pong echoes the timestamp and offline magic.
    stamp = (time.time_ns() // 1_000_000).to_bytes(8, "big")
    magic = bytes.fromhex("00ffff00fefefefefdfdfdfd12345678")
    pong = query(direct, b"\x01" + stamp + magic + (1).to_bytes(8, "big"), host=args.host)
    if not pong.startswith(b"\x1c" + stamp) or pong[17:33] != magic:
        raise SystemExit(f"UDP {direct} did not return a matching RakNet pong")
    print(f"UDP {direct} RakNet ping passed")


if __name__ == "__main__":
    main()
