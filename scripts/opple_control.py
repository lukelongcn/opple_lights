#!/usr/bin/env python3
"""Clean-room LAN controller for the authorised OPPLE Wellsky ceiling light.

Protocol reconstructed from vendor app 5.8.0 (com.opple.smarthome) and verified
against 192.168.31.146. No vendor code, account, cloud service or token is used.

Usage:
  python3 opple_lights/scripts/opple_control.py query
  python3 opple_lights/scripts/opple_control.py power --value 0        # off
  python3 opple_lights/scripts/opple_control.py power --value 1        # on
  python3 opple_lights/scripts/opple_control.py brightness --value 64  # raw 2..255
  python3 opple_lights/scripts/opple_control.py cct --value 3500       # kelvin
  python3 opple_lights/scripts/opple_control.py discover

UDP port 55001 must be free. Discovery sends subnet-broadcast and unicast
probes; the lamp answers control/query by unicast to this host on port 55001.
"""
from __future__ import annotations

import argparse
import json
import random
import select
import socket
import struct
import sys
import time
from pathlib import Path

from opple_v2 import build_v2, hexdump

TARGET = "192.168.31.146"
LOCAL = "192.168.31.21"
PORT = 55001

# Action codes from the vendor app's embedded light definitions.
ACTIONS = {
    "power": 0x03110000,       # request U8 key 1: 0=off, 1=on; reply 0x03120000
    "brightness": 0x03130000,  # request U8 key 1: 2..255; reply 0x03140000
    "cct": 0x031B0000,         # request U16 key 1: kelvin; reply 0x031C0000
    "query": 0x030F0000,       # empty body; reply 0x03100000, 80-byte state
}

# The vendor app decrypts replies with the discovered device MAC. For LAN
# frames only the payload starting at byte 124 is XORed.
def lan_xor(frame: bytes, mac: bytes) -> bytes:
    if len(mac) != 6:
        raise ValueError("MAC must be six bytes")
    out = bytearray(frame)
    for i in range(124, len(out)):
        out[i] ^= mac[(i - 124) % 6]
    return bytes(out)


def parse_header(frame: bytes) -> dict:
    if len(frame) < 124:
        raise ValueError("short frame")
    w = struct.unpack(">31I", frame[:124])
    return {
        "src_ip": socket.inet_ntoa(frame[0:4]), "src_port": w[1],
        "dst_ip": socket.inet_ntoa(frame[8:12]), "dst_port": w[3],
        "l2_type": w[4], "l3_version": w[5], "serv_type": w[6], "data_len": w[7],
        "l3_id": w[8], "offset": w[9], "ttl": w[10], "proto": w[11], "l3_checksum": w[12],
        "src_service_flag": w[13], "src_obj_type": w[14], "src_obj_id": w[15],
        "src_obj_id1": w[16], "src_obj_id2": w[17], "src_obj_id3": w[18],
        "dst_service_flag": w[19], "dst_obj_type": w[20], "dst_obj_id": w[21],
        "dst_obj_id1": w[22], "dst_obj_id2": w[23], "dst_obj_id3": w[24],
        "src_trans_no": w[25], "dst_trans_no": w[26], "msg_len": w[27], "checksum": w[28],
        "msg_type": w[29], "reserve": w[30],
    }


def parse_search_body(frame: bytes) -> dict:
    # The vendor's U64 getter consumes eight bytes for the 48-bit MAC, hence
    # the two padding bytes after the six MAC bytes on the wire.
    d = struct.unpack(">B H H H H 6s 2x H I I I 4s H 16s", frame[124:177])
    b = frame[124:]
    return {
        "opcode": d[0], "agent_flag": d[1],
        "product_class": d[2], "product_sku": d[3], "class_sku": f"0x{(d[2] << 16) | d[3]:08X}",
        "source_type": d[4], "mac": ":".join(f"{x:02x}" for x in d[5]),
        "object_type": d[6], "device_id": d[7], "object_id_high": d[8], "version": d[9],
        "local_ip": socket.inet_ntoa(d[10]), "local_port": d[11],
        "desc": d[12].rstrip(b"\0").decode("utf-8", "replace"),
        "project_key_present": len(b) >= 61 and b[53:57] == bytes.fromhex("aabbcc01"),
        "project_code": struct.unpack(">I", b[57:61])[0] if len(b) >= 61 else None,
        "body_len": len(b),
    }


def parse_state(payload: bytes) -> dict:
    """Fields reported by the 80-byte answer to QUERY (0x030F0000)."""
    if len(payload) < 9:
        raise ValueError("short query answer")
    return {
        "power_on": payload[1], "brightness": payload[2],
        "color_temperature_kelvin": int.from_bytes(payload[7:9], "big"),
        "payload_hex": payload.hex(),
    }


def discover(target: str = TARGET, local_ip: str = LOCAL, wait: float = 3.0) -> dict:
    """Modern Opple v2 discovery. No state change."""
    pkt = build_v2(0x02010000, src_ip=local_ip, dst_ip="255.255.255.255", dst_port=PORT)
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    s.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
    s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    s.bind(("0.0.0.0", PORT)); s.setblocking(False)
    # Send both the directed /24 broadcast and a unicast probe. The lamp may
    # ignore one path transiently (observed after long idle), while the other
    # still answers. Limited 255.255.255.255 broadcast was not answered.
    s.sendto(pkt, (local_ip.rsplit(".", 1)[0] + ".255", PORT))
    s.sendto(pkt, (target, PORT))
    found = None; deadline = time.monotonic() + wait
    try:
        while time.monotonic() < deadline:
            r, _, _ = select.select([s], [], [], max(0, deadline - time.monotonic()))
            if not r: break
            d, a = s.recvfrom(4096)
            if a[0] != target or len(d) < 177 or d[0:4] != socket.inet_aton(target):
                continue
            h = parse_header(d)
            if h["msg_type"] == 0x02020000 and h["dst_port"] == PORT:
                found = {"header": h, "device": parse_search_body(d), "raw_hex": d.hex()}
                break
    finally:
        s.close()
    if not found:
        raise RuntimeError("lamp did not answer Opple v2 discovery")
    return found


def send_action(target: str, msg_type: int, body: bytes, *, mac_hex: str, device_id: int,
                src_obj_id: int = 0, wait: float = 3.0, local_ip: str = LOCAL) -> dict:
    """Send one action and return matching direct replies from the lamp."""
    mac = bytes.fromhex(mac_hex.replace(":", "").replace("-", ""))
    plain = build_v2(msg_type, body, src_ip="0.0.0.0", src_port=PORT, dst_ip=target, dst_port=PORT,
                     proto=0, src_obj_id=src_obj_id, dst_obj_id=device_id, dst_obj_type=1)
    tx = time.time()
    wire = lan_xor(plain, mac)
    req = parse_header(plain)
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    s.bind(("0.0.0.0", PORT)); s.setblocking(False)
    replies = []
    try:
        s.sendto(wire, (target, PORT))
        deadline = time.monotonic() + wait
        while time.monotonic() < deadline:
            r, _, _ = select.select([s], [], [], max(0, deadline - time.monotonic()))
            if not r: break
            d, a = s.recvfrom(8192)
            if a[0] != target or d == wire: continue
            h = parse_header(d)
            rec = {"header": h, "len": len(d), "raw_hex": d.hex()}
            # Direct replies use Proto=4, are addressed to this host, and echo
            # our transaction number. Decrypt their payload with the MAC key.
            if h["proto"] == 4 and h["dst_ip"] == local_ip and h["dst_obj_type"] == 0:
                payload = lan_xor(d, mac)[124:]
                rec["decrypted_payload_hex"] = payload.hex()
                rec["transaction_matches"] = h["src_trans_no"] == req["src_trans_no"]
                if msg_type == ACTIONS["query"] and h["msg_type"] == 0x03100000:
                    rec["state"] = parse_state(payload)
                elif h["msg_type"] == msg_type + 0x00010000 and len(payload) == 1:
                    rec["ack_code"] = payload[0]
                replies.append(rec)
    finally:
        s.close()
    return {"action": msg_type, "request_body_hex": body.hex(), "request_plain_hex": plain.hex(),
            "request_wire_hex": wire.hex(), "replies": replies, "tx_epoch": tx}


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("action", choices=list(ACTIONS) + ["discover"])
    ap.add_argument("--target", default=TARGET)
    ap.add_argument("--local-ip", default=LOCAL)
    ap.add_argument("--value", type=int)
    ap.add_argument("--device-id", type=lambda x: int(x, 0))
    ap.add_argument("--mac-hex")
    ap.add_argument("--src-obj-id", type=lambda x: int(x, 0), default=0)
    ap.add_argument("--wait", type=float, default=3.0)
    ap.add_argument("--show-frames", action="store_true")
    ap.add_argument("--out")
    args = ap.parse_args()

    if args.action == "discover":
        result = discover(args.target, args.local_ip, args.wait)
        text = json.dumps(result, indent=2, ensure_ascii=False)
        print(text)
        if args.out:
            Path(args.out).write_text(text + "\n")
        return 0
    else:
        if bool(args.mac_hex) != (args.device_id is not None):
            raise SystemExit("--mac-hex and --device-id must be supplied together to skip discovery")
        if args.mac_hex and args.device_id is not None:
            mac_hex, device_id = args.mac_hex, args.device_id
        else:
            info = discover(args.target, args.local_ip, args.wait)
            mac_hex, device_id = info["device"]["mac"], info["device"]["device_id"]
        action = args.action
        if action == "query":
            body = b""
        elif action == "power":
            if args.value not in (0, 1): raise SystemExit("power value must be 0 or 1")
            body = bytes([args.value])
        elif action == "brightness":
            if args.value is None or not 2 <= args.value <= 255: raise SystemExit("brightness must be 2..255")
            body = bytes([args.value])
        elif action == "cct":
            if args.value is None or not 1800 <= args.value <= 12000:
                raise SystemExit("cct value must be 1800..12000 kelvin")
            body = struct.pack(">H", args.value)
        result = send_action(args.target, ACTIONS[action], body, mac_hex=mac_hex, device_id=device_id,
                             src_obj_id=args.src_obj_id, wait=args.wait, local_ip=args.local_ip)
        result.update({"action_name": action, "value": args.value, "mac": mac_hex, "device_id": device_id})
        if args.show_frames:
            print("TX plain:\n" + hexdump(bytes.fromhex(result["request_plain_hex"])))
            print("TX wire:\n" + hexdump(bytes.fromhex(result["request_wire_hex"])))
        summary = [{"msg_type": f"0x{r['header']['msg_type']:08X}", "length": r["len"],
                    **({"ack_code": r["ack_code"]} if "ack_code" in r else {}),
                    **({"state": r["state"]} if "state" in r else {})} for r in result["replies"]]
        print(json.dumps({"action": action, "value": args.value, "device": f"{args.target} ({mac_hex})", "replies": summary}, indent=2, ensure_ascii=False))
        if args.out:
            Path(args.out).write_text(json.dumps(result, indent=2, ensure_ascii=False) + "\n")
        if action == "query":
            confirmed = any("state" in reply for reply in result["replies"])
        else:
            confirmed = any(reply.get("ack_code") == 0 for reply in result["replies"])
        if not confirmed:
            print("error: lamp did not return a confirmed success response", file=sys.stderr)
            return 1
        return 0


if __name__ == "__main__":
    raise SystemExit(main())
