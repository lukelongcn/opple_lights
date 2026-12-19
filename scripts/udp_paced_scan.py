#!/usr/bin/env python3
"""Paced, unprivileged UDP reachability scan. Read-only: 8 zero bytes per port."""
from __future__ import annotations

import argparse
import json
import selectors
import socket
import time
from pathlib import Path

PROBE = b"\x00" * 8


def scan_batch(host: str, ports: list[int], timeout: float) -> tuple[dict[int, str], dict[int, str]]:
    sel = selectors.DefaultSelector()
    socks: dict[int, socket.socket] = {}
    states: dict[int, str] = {}
    replies: dict[int, str] = {}
    try:
        for port in ports:
            s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            s.setblocking(False)
            try:
                s.connect((host, port))
                s.send(PROBE)
            except OSError as exc:
                states[port] = f"send-error:{exc.errno}"
                s.close()
                continue
            socks[port] = s
            sel.register(s, selectors.EVENT_READ, port)
        deadline = time.monotonic() + timeout
        while sel.get_map():
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                break
            for key, _ in sel.select(remaining):
                port = key.data
                s = key.fileobj
                try:
                    data = s.recv(4096)
                    replies[port] = data.hex()
                    states[port] = "reply"
                except BlockingIOError:
                    continue
                except ConnectionRefusedError:
                    states[port] = "refused"
                except OSError as exc:
                    states[port] = f"error:{exc.errno}"
                sel.unregister(s)
        for port in socks:
            states.setdefault(port, "silent")
    finally:
        for s in socks.values():
            s.close()
        sel.close()
    return states, replies


def confirm(host: str, ports: list[int], timeout: float) -> dict[int, str]:
    result: dict[int, str] = {}
    for port in ports:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.settimeout(timeout)
        try:
            s.connect((host, port))
            s.send(PROBE)
            result[port] = "reply:" + s.recv(4096).hex()
        except ConnectionRefusedError:
            result[port] = "refused"
        except socket.timeout:
            result[port] = "silent"
        except OSError as exc:
            result[port] = f"error:{exc.errno}"
        finally:
            s.close()
    return result


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("host")
    ap.add_argument("--first", type=int, default=1)
    ap.add_argument("--last", type=int, default=65535)
    ap.add_argument("--batch", type=int, default=12)
    ap.add_argument("--timeout", type=float, default=0.13)
    ap.add_argument("--pause", type=float, default=0.018)
    ap.add_argument("--out", required=True)
    args = ap.parse_args()

    states: dict[int, str] = {}
    replies: dict[int, str] = {}
    t0 = time.monotonic()
    last_report = t0
    for start in range(args.first, args.last + 1, args.batch):
        batch = list(range(start, min(start + args.batch, args.last + 1)))
        st, rep = scan_batch(args.host, batch, args.timeout)
        states.update(st)
        replies.update(rep)
        time.sleep(args.pause)
        now = time.monotonic()
        if now - last_report >= 10:
            counts = {name: sum(v == name for v in states.values()) for name in ("refused", "silent", "reply")}
            print(f"progress {len(states)}/{args.last-args.first+1} elapsed={now-t0:.1f}s {counts} replies={sorted(int(x) for x in replies)}", flush=True)
            last_report = now
    cool = time.monotonic() + 2
    while time.monotonic() < cool:
        time.sleep(.1)
    silent = sorted(p for p, st in states.items() if st == "silent" or st.startswith("error:"))
    print(f"pass done, confirming {len(silent)} silent/error candidates", flush=True)
    confirm1 = confirm(args.host, silent, .45)
    still = [p for p, st in confirm1.items() if st == "silent" or st.startswith("error:")]
    time.sleep(2)
    confirm2 = confirm(args.host, still, .65) if still else {}
    for port, outcome in {**confirm1, **confirm2}.items():
        states[port] = outcome
        if outcome.startswith("reply:"):
            replies[port] = outcome[len("reply:"):]
    summary = {
        "host": args.host, "first": args.first, "last": args.last, "payload_hex": PROBE.hex(),
        "elapsed_seconds": round(time.monotonic()-t0, 2),
        "counts": {name: sum(st == name for st in states.values()) for name in ("refused", "silent", "reply")},
        "silent_ports": sorted(p for p, st in states.items() if st == "silent"),
        "reply_ports": sorted(int(p) for p in replies), "replies": replies, "states": states,
    }
    Path(args.out).write_text(json.dumps(summary, indent=2, sort_keys=True) + "\n")
    print(json.dumps({k: v for k, v in summary.items() if k not in ("states", "replies")}, indent=2), flush=True)


if __name__ == "__main__":
    main()
