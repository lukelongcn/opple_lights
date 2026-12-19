#!/usr/bin/env python3
"""Clean-room implementation of the modern Opple Home LAN UDP frame.

Derived from the vendor APK's React Native bytecode:
  OppleLink (20) + OppleNetwork (80) + OppleSession (16) + OppleAppHead (8)
  + body. CRC-16/XMODEM covers session+app+body (offset 100 to end).
This module currently implements only discovery/search frames (read-only).
"""
from __future__ import annotations
import argparse, json, random, select, socket, struct, time
from pathlib import Path

MSG = {
    "ListenLanDevice": 0x02020000,
    "SearchDevice_req": 0x02010000,
    "SearchDevice_res": 0x02020000,
    "IOT_ID_Regist_ext_req": 309893872,
    "IOT_ID_Regist_ext_res": 309893873,
    "Handshake_req": 309893870,
    "Handshake_res": 309893871,
    "ProjectCodeKey": 2864434177,
    "GroupControl_req": 64356352,
}
LOCAL_PORT = 55001


def crc16(data: bytes) -> int:
    crc = 0
    for b in data:
        crc ^= b << 8
        for _ in range(8):
            crc = (((crc << 1) ^ 0x1021) if crc & 0x8000 else crc << 1) & 0xffff
    return crc


def build_v2(msg_type: int, body: bytes = b"", *, src_ip: str, src_port: int = LOCAL_PORT,
             dst_ip: str = "255.255.255.255", dst_port: int = LOCAL_PORT, trans_no: int | None = None,
             proto: int = 1, src_obj_id: int = 0, dst_obj_id: int = 0,
             dst_obj_type: int = 1, src_obj_type: int = 0, dst_trans_no: int | None = None,
             src_service_flag: int = 0, dst_service_flag: int = 0,
             l3_checksum: int = 0, serv_type: int = 0, reserve: int = 0) -> bytes:
    if trans_no is None:
        # Vendor getSrcTransNo(): time-derived 32-bit nonce.
        now = int(time.time() * 1000)
        trans_no = (((random.randint(1, 15) ^ (now & 15)) << 16) | (now & 0xffff)) & 0xffffffff
    if dst_trans_no is None:
        dst_trans_no = trans_no
    u32 = lambda n: struct.pack(">I", n & 0xffffffff)
    link = socket.inet_aton(src_ip) + u32(src_port) + socket.inet_aton(dst_ip) + u32(dst_port) + u32(0x03F2)
    network = b"".join(u32(v) for v in (0x2775, serv_type, 104 + len(body), 1, 2, 3, proto, l3_checksum,
              src_service_flag, src_obj_type, src_obj_id, 0, 0, 0,
              dst_service_flag, dst_obj_type, dst_obj_id, 0, 0, 0))
    session_zero = u32(trans_no) + u32(dst_trans_no) + u32(24 + len(body)) + u32(0)
    app = u32(msg_type) + u32(reserve)
    checksum = crc16(session_zero + app + body)
    packet = link + network + u32(trans_no) + u32(dst_trans_no) + u32(24 + len(body)) + u32(checksum) + app + body
    assert len(packet) == 124 + len(body)
    return packet


def hexdump(data: bytes) -> str:
    out = []
    for i in range(0, len(data), 16):
        chunk = data[i:i+16]
        out.append(f"{i:04x}  {chunk.hex(' '):<47}  {''.join(chr(c) if 32 <= c < 127 else '.' for c in chunk)}")
    return "\n".join(out)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--src-ip", default="192.168.31.21")
    ap.add_argument("--dst", default="192.168.31.255")
    ap.add_argument("--port", type=int, default=LOCAL_PORT)
    ap.add_argument("--bind-port", type=int, default=0)
    ap.add_argument("--wait", type=float, default=3.0)
    ap.add_argument("--trans", type=lambda s: int(s, 0), default=None)
    ap.add_argument("--l3-checksum", type=lambda s: int(s, 0), default=0)
    ap.add_argument("--serv-type", type=lambda s: int(s, 0), default=0)
    ap.add_argument("--out", default="")
    args = ap.parse_args()
    pkt = build_v2(MSG["SearchDevice_req"], src_ip=args.src_ip, dst_port=args.port, trans_no=args.trans,
                   l3_checksum=args.l3_checksum, serv_type=args.serv_type)
    print(f"tx {len(pkt)} bytes to {args.dst}:{args.port}\n{hexdump(pkt)}")
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    s.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
    s.bind(("0.0.0.0", args.bind_port)); s.setblocking(False)
    print("local socket", s.getsockname())
    s.sendto(pkt, (args.dst, args.port))
    replies = []
    deadline = time.monotonic() + args.wait
    while time.monotonic() < deadline:
        r, _, _ = select.select([s], [], [], max(0, deadline - time.monotonic()))
        if not r:
            break
        data, addr = s.recvfrom(4096)
        replies.append({"from": addr[0], "port": addr[1], "hex": data.hex()})
        print(f"rx {len(data)} bytes from {addr[0]}:{addr[1]}\n{hexdump(data)}")
    if args.out:
        Path(args.out).write_text(json.dumps({"request_hex": pkt.hex(), "replies": replies}, indent=2) + "\n")
    print("replies:", len(replies))

if __name__ == "__main__":
    main()
