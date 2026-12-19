#!/usr/bin/env python3
"""Read-only unprivileged UDP reachability scan for one explicitly supplied host.

A connected UDP socket reports ICMP port-unreachable as ECONNREFUSED. This
distinguishes refused ports from silent ones without putting the interface in
promiscuous mode. The 8-byte zero payload is not a control command.
"""
from __future__ import annotations

import argparse
import errno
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
        while sel.get_map() and time.monotonic() < deadline:
            for key, _ in sel.select(max(0.0, deadline - time.monotonic())):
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
                else:
                    # A zero-length datagram is still a successful reply.
                    if port not in replies:
                        replies[port] = ""
                sel.unregister(s)
        for port, s in socks.items():
            states.setdefault(port, "silent")
    finally:
        for s in socks.values():
            try:
                s.close()
            except OSError:
                pass
        sel.close()
    return states, replies


def reprobe_silent(host: str, ports: list[int], timeout: float = 0.35, rounds: int = 2) -> dict[int, str]:
    results: dict[int, str] = {}
    for i, port in enumerate(ports):
        outcome = "silent"
        for _ in range(rounds):
            s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            s.settimeout(timeout)
            try:
                s.connect((host, port))
                s.send(PROBE)
                data = s.recv(4096)
                outcome = f"reply:{data.hex()}"
                break
            except ConnectionRefusedError:
                outcome = "refused"
                break
            except socket.timeout:
                continue
            except OSError as exc:
                outcome = f"error:{exc.errno}"
                break
            finally:
                s.close()
        results[port] = outcome
        if i % 50 == 49:
            print(f"  reprobe {i + 1}/{len(ports)}", flush=True)
    return results


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("host")
    ap.add_argument("--first", type=int, default=1)
    ap.add_argument("--last", type=int, default=65535)
    ap.add_argument("--batch", type=int, default=512)
    ap.add_argument("--timeout", type=float, default=0.22)
    ap.add_argument("--out", required=True)
    args = ap.parse_args()

    all_states: dict[int, str] = {}
    all_replies: dict[int, str] = {}
    candidates: list[int] = []
    t0 = time.monotonic()
    ports = list(range(args.first, args.last + 1))
    for offset in range(0, len(ports), args.batch):
        batch = ports[offset:offset + args.batch]
        states, replies = scan_batch(args.host, batch, args.timeout)
        all_states.update(states)
        all_replies.update(replies)
        candidates.extend(p for p, state in states.items() if state == "silent")
        errors = {p: st for p, st in states.items() if not st in ("refused", "silent", "reply")}
        if errors:
            print("batch errors", list(errors.items())[:8], flush=True)
        if (offset // args.batch) % 16 == 15:
            print(f"scanned {offset + len(batch)}/{len(ports)} candidates={len(candidates)} elapsed={time.monotonic()-t0:.1f}s", flush=True)

    print(f"first pass done: {len(ports)} ports in {time.monotonic()-t0:.1f}s; retesting {len(candidates)} silent candidates", flush=True)
    rechecks = reprobe_silent(args.host, candidates)
    for port, outcome in rechecks.items():
        all_states[port] = outcome
        if outcome.startswith("reply:"):
            all_replies[port] = outcome[len("reply:"):]
    silent = sorted(p for p, st in all_states.items() if st == "silent")
    replies = sorted(int(p) for p in all_replies)
    summary = {
        "host": args.host,
        "first": args.first,
        "last": args.last,
        "payload_hex": PROBE.hex(),
        "elapsed_seconds": round(time.monotonic() - t0, 2),
        "counts": {
            "scanned": len(ports),
            "refused": sum(st == "refused" for st in all_states.values()),
            "silent": len(silent),
            "reply": len(replies),
            "other": sum(st not in ("refused", "silent", "reply") for st in all_states.values()),
        },
        "silent_ports": silent,
        "reply_ports": replies,
        "replies": all_replies,
        "states": all_states,
    }
    Path(args.out).write_text(json.dumps(summary, indent=2, sort_keys=True) + "\n")
    print(json.dumps({k: v for k, v in summary.items() if k not in ("states", "replies")}, indent=2))


if __name__ == "__main__":
    main()
