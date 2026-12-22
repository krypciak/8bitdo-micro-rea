#!/usr/bin/env python3
"""Robust FF13 GATT probe driver for btgatt-client.

Unlike a shell pipeline, this waits for the btgatt-client prompt and for GATT
discovery to complete before issuing each command, avoiding the race that
produced `GATT client not initialized` / failed reads.

Usage:
  sudo -v
  python3 tools/ff13_driver.py --mac E4:17:D8:1D:2F:38 --write 0xa1 --hold 30
  python3 tools/ff13_driver.py --mac E4:17:D8:1D:2F:38 --write 0xa0 --hold 5
"""
import argparse
import select
import subprocess
import sys
import time

PROMPT = b"# "


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--mac", required=True)
    ap.add_argument("--iface", default="hci0")
    ap.add_argument("--addrtype", default="public")
    ap.add_argument("--write", help="byte to write to FF13 (0xNN), e.g. 0xa1")
    ap.add_argument("--hold", type=int, default=30)
    ap.add_argument("--handle", default="0x000e")
    ap.add_argument("--keepalive-handle", default="0x0007")
    args = ap.parse_args()

    cmd = ["sudo", "-n", "btgatt-client", "-i", args.iface,
           "-d", args.mac, "-t", args.addrtype]
    p = subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                         stderr=subprocess.STDOUT, bufsize=0)

    buf = bytearray()

    def pump(timeout=2.0, until=None):
        end = time.time() + timeout
        while time.time() < end:
            r, _, _ = select.select([p.stdout], [], [], 0.1)
            if r:
                chunk = os.read(p.stdout.fileno(), 4096)
                if not chunk:
                    break
                buf.extend(chunk)
                sys.stdout.buffer.write(chunk)
                sys.stdout.buffer.flush()
            if until and until in buf.decode("utf-8", "replace"):
                return True
        return False

    def wait_prompt(timeout=5.0):
        # Prompt appears after every processed command.
        return pump(timeout, until="# ")

    # Wait until the initial prompt after connect.
    pump(5.0, until="# ")

    # 1) Discover services, then wait for discovery-complete marker.
    p.stdin.write(b"services\n")
    pump(10.0, until="GATT discovery procedures complete")
    wait_prompt()

    # 2) Read readable characteristics (safe).
    p.stdin.write(f"read-value {args.keepalive_handle}\n".encode())
    wait_prompt()

    # 3) Subscribe to FF13 notifications.
    p.stdin.write(f"register-notify {args.handle}\n".encode())
    pump(5.0, until="Registered notify handler!")
    wait_prompt()

    # 4) Optional start/stop command.
    if args.write:
        p.stdin.write(f"write-value {args.handle} {args.write}\n".encode())
        pump(5.0, until="Write")
        wait_prompt()

    # 5) Keep the link alive and collect notifications for --hold seconds.
    end = time.time() + args.hold
    while time.time() < end and p.poll() is None:
        p.stdin.write(f"read-value {args.keepalive_handle}\n".encode())
        pump(2.0)

    # btgatt-client has no 'exit' command; terminate it explicitly.
    if p.poll() is None:
        p.terminate()
    try:
        p.wait(timeout=5)
    except subprocess.TimeoutExpired:
        p.kill()
        p.wait(timeout=5)
    print("\n[driver done]")


if __name__ == "__main__":
    import os
    main()
