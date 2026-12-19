# opple_lights — 欧普天境吸顶灯局域网直连逆向记录

## 结果

**成功。** 在不使用欧普账号、云端 token、手机 App 运行实例或任何硬件改动的情况下，已通过局域网直接控制目标灯并读回灯具报告的真实状态。

> 日常操作、参数、输出判读与故障恢复见[命令手册](MANUAL.md)；本文侧重协议逆向依据与实测记录。
> 也可通过 DSH skill `opple-lights` 调用，入口为[工作区 skill 文件](../.dsh/skills/opple-lights/SKILL.md)。

- 第一盏（天境吸顶灯）目标：`192.168.31.146`，MAC `88:a6:8d:37:cb:2e`
- 发现到的型号字段：`ProductClass=0x2907`、`ProductSku=0x0004`（即 `0x29070004`）
- 设备号 `ObjectIDL=4754860`，ProjectCode `2030`
- 第一盏初始验证结束状态：**开灯、亮度原始值 `128`、色温 `4000 K`**

这次成功的关键是：旧版 `pyoppleio` 的报文格式或源端口不对；新固件仍监听 UDP `55001`，但采用欧普新版 `OppleLink/OppleNetwork/OppleSession/OppleAppHead` 帧，并且**发现应答只会被本机绑定 UDP `55001` 的套接字收到**。控制/查询应答则单播回本机 `55001`。

## 局域网内的全部欧普灯（2026-12-19）

对 `192.168.31.0/24` 逐地址做 Opple v2 发现后，共发现 4 盏欧普灯：`.146`、`.208`、`.110`、`.161`。四盏均可查询，并且都通过了“亮度写入 → 查询读回 → 恢复”的控制验证。完整身份、控制矩阵和证据见[欧普灯清单](LIGHTS.md)。

## 第二盏灯（型号 `0x29010002`，`192.168.31.208`）

用户指定的另一盏欧普灯是 `192.168.31.208`。本轮最初探测时该地址暂时离线（ping 超时、ARP incomplete），稍后恢复上线；上线后确认再次成为有效的欧普设备：

| 项目 | 值 |
|---|---|
| 当前地址 | `192.168.31.208`，UDP `55001` |
| MAC | `90:7a:be:00:e9:bc` |
| 设备号 | `4754861`（`0x00488dad`） |
| 型号 / 描述 | `0x29010002` / `Digt_E9BC` |
| 协议版本值 | `1984` |

它使用同一套 UDP 帧和 MAC 异或混淆，现有控制器可用。初始查询为开灯、亮度 `255`、色温 `5700 K`；经 `255 → 254 → 255` 的亮度写入与查询读回确认可控。后续实际关灯、开灯和调暗也已用查询读回确认；色温只做过幂等 ACK 测试。详情、命令、地址漂移提示和限制见 [第二盏灯记录](SECOND_LIGHT.md)。

> 后续全量扫描还发现 `192.168.31.110`（型号 `0x29010001`）与 `192.168.31.161`（型号 `0x29010002`）。用户要求对局域网内其他欧普灯全部尝试本地控制，这两盏也已纳入[欧普灯清单](LIGHTS.md)。`.110` 的早期记录在 [extra-opple-110](evidence/extra-opple-110/)。

## 实测状态闭环

每次写入后立即发 `0x030F0000` 查询，由灯具上报的状态确认：

| 操作 | 动作应答 | 随后查询到的灯具状态（电源 / 亮度 / 色温） |
|---|---|---|
| 基线 | — | 开 / 128 / 4000 K |
| 关灯（power=0） | `0x03120000`，正文 `00` | **关 / 128 / 4000 K** |
| 开灯（power=1） | `0x03120000`，正文 `00` | **开 / 128 / 4000 K** |
| 调暗（brightness=64） | `0x03140000`，正文 `00` | 开 / **64** / 4000 K |
| 调亮（brightness=128） | `0x03140000`，正文 `00` | 开 / **128** / 4000 K |
| 调色温（3500 K） | `0x031C0000`，正文 `00` | 开 / 128 / **3500 K** |
| 恢复色温（4000 K） | `0x031C0000`，正文 `00` | 开 / 128 / **4000 K** |
| 最终幂等亮度写入（128） | `0x03140000`，正文 `00` | 开 / 128 / 4000 K |

证据：[控制矩阵原始记录](evidence/control-matrix.json)、[可读矩阵日志](evidence/control-matrix.txt)、[最终状态](evidence/final-state.json)。

## 协议摘要（由官方 App 5.8.0 字节码还原并实机验证）

安装包 `com.opple.smarthome` 是 React Native 应用；Hermes 字节码中保留了 `OppleUDPMsgType`、`OppleUDPPort.LocalPort=55001`、`getPduPacketData`、`encryptLanData`、`decryptLanData`、`generatePasswordKey`、`parserUdpDevice` 等函数。按这些函数自行用 Python 重新实现，不运行 App、不调用云端。

### 帧头

124 字节、均为大端 32 位字段，共 31 个字：

| 偏移 | 字段 | 说明 |
|---|---|---|
| 0x00 | SrcIP | 4 字节 IPv4 |
| 0x04 | SrcPort | 请求通常为 55001 |
| 0x08 | DstIP | 4 字节 |
| 0x0c | DstPort | 55001 |
| 0x10 | L2Type | `0x000003f2` |
| 0x14 | L3Version | `0x00002775` |
| 0x18 | ServType | 0 |
| 0x1c | DataPkgLen | `104 + len(body)` |
| 0x20 | L3Id | 1 |
| 0x24 | Offset | 2 |
| 0x28 | Ttl | 3 |
| 0x2c | Proto | 请求 `0`；发现应答 `4`；通用广播 `3` |
| 0x30 | L3ChkSum | 请求 0（设备应答中为 5） |
| 0x34 | SrcServiceFlag / SrcObjectType / SrcObjectID0..3 | 依次各 4 字节 |
| 0x4c | DstServiceFlag / DstObjectType / DstObjectID0..3 | 灯控制时 DstObjectType=1、DstObjectID0=4754860 |
| 0x64 | SrcTransNo | 32 位事务号；App 使用时间派生的 `((1..15 ^ (ms&15))<<16) OR (ms&0xffff)` |
| 0x68 | DstTransNo | 请求中通常等于 SrcTransNo |
| 0x6c | MsgLen | `24 + len(body)` |
| 0x70 | CheckSum | CRC-16/XMODEM（poly 0x1021、init 0），输入为偏移 100 起的 SrcTransNo…正文 |
| 0x74 | MsgType | 动作码 |
| 0x78 | Reserve | 0 |
| 0x7c | Body | 载荷 |

### 局域网载荷异或

`getPduPacketData` 先以明文构造帧和 CRC；`SendUdpLanMsg` 随后对偏移 **124 起至末尾** 的每个字节异或 `MAC[(i-124) % 6]`。6 字节密钥来自灯具 MAC `88 a6 8d 37 cb 2e`。帧头前 124 字节不加密。这是固定密钥异或混淆，不等同于强认证；本文只操作已授权设备所在的本地网络。

### 发现

- 请求：`MsgType=0x02010000`，无正文，UDP 绑本机 `55001`。最初通过定向子网广播 `192.168.31.255:55001` 得到应答；晨间长空闲后仅广播曾漏应答，而单播目标 `55001` 仍成功。因此当前控制器同时发送定向广播与单播探测，接受任意目的地址、但源为目标的 `0x02020000` 有效应答。
- 应答：`MsgType=0x02020000`，来自 `192.168.31.146`，187 字节。
- 应答正文从偏移 124 起：`OpCode U8, AgentFlag U16, ProductClass U16, ProductSku U16, SourceType U16, MacAddr U6 + 2 字节对齐, ObjectType U16, ObjectIDL U32, ObjectIDH U32, Version U32, LocalIP U32, LocalPort U16, Desc 16字节`，末尾 10 字节含 `AABBCC01` 标识及 ProjectCode。

本机观察到：`ProductClass=0x2907, ProductSku=4, MacAddr=88a68d37cb2e, LocalIP=192.168.31.146, LocalPort=55001, Desc=Digt_CB2E, ProjectCode=2030`。证据：[发现结果](evidence/discovery.json)。

### 单灯控制/查询

App 的 `getDeviceControl → SendUdpLanMsg → getPduPacketData → encryptLanData` 路径对应以下请求：`SrcIP=0.0.0.0`、`DstIP=灯 IP`、`Proto=0`、`SrcObjectID0=0`（本次实测值；App 正常路径放账号/工程相关数值）、`DstObjectID0=4754860`、`DstObjectType=1`、`SrcTransNo=DstTransNo`。

| 动作 | 请求 MsgType | 请求正文 | 应答 MsgType | 应答正文（MAC 异或解密后） |
|---|---|---|---|---|
| 开关 | `0x03110000` | U8：`00` 关 / `01` 开，1 字节 | `0x03120000` | `00` = 成功 |
| 普通亮度 | `0x03130000` | U8：`02`–`ff`，1 字节 | `0x03140000` | `00` = 成功 |
| 普通色温 | `0x031B0000` | U16 大端，开尔文 | `0x031C0000` | `00` = 成功 |
| 状态查询 | `0x030F0000` | 空，0 字节 | `0x03100000` | 80 字节状态 |

查询应答解密后，实测字段为：`payload[1]` 电源（0/1）、`payload[2]` 亮度原始值（2–255）、`payload[7:9]` 大端色温 K。写入后查询值随命令精确改变，是“实际控制生效”的直接证据。注：亮度 128 是协议原始值，未假定它等于百分比的精确换算。

## 复现

只依赖 Python 3 标准库。在工作区根目录执行；运行期间不要同时启动会占用 UDP `55001` 的其他程序。

```bash
python3 opple_lights/scripts/opple_control.py discover
python3 opple_lights/scripts/opple_control.py query
python3 opple_lights/scripts/opple_control.py power --value 0
python3 opple_lights/scripts/opple_control.py power --value 1
python3 opple_lights/scripts/opple_control.py brightness --value 64
python3 opple_lights/scripts/opple_control.py brightness --value 128
python3 opple_lights/scripts/opple_control.py cct --value 3500
python3 opple_lights/scripts/opple_control.py cct --value 4000
```

`--show-frames` 可打印明文请求帧和线上异或后的帧。`opple_v2.py` 是帧编码/CRC/发现库；`udp_scan.py` 与 `udp_paced_scan.py` 是排查阶段使用的只读端口扫描器。

控制器的退出码、`--out` JSON 字段、发现超时的显式身份备用写法与恢复步骤均记录在[命令手册](MANUAL.md)。

## 排查范围与边界

- 完整 UDP 1–65535 扫描：65534 个端口均返回 ICMP 端口不可达；只有 `55001` 静默并证实为服务端口。证据：[全端口 UDP 扫描汇总](evidence/udp-all-ports.json)。
- TCP：前 1000 常用端口全部被拒绝；另检查了若干控制/HTTP/RTSP/CoAP 等高位端口，未发现服务。未做无限制的 TCP 全端口断言。
- 旧版 `pyoppleio` 报文、旧式 miIO、CoAP、SSDP、mDNS、DTLS 等不是本灯的可用控制入口。
- 测试仅写入用户授权的灯：未改配网、未重启、未升级/降级固件、未恢复出厂设置、未尝试云端账号登录。未测试固件允许的全部动作和全部亮度/色温边界。
- 当前已登记的四盏欧普灯为 `.146`、`.208`、`.110`、`.161`，四盏的查询、亮度写入读回和开关实际切换均已验证；色温实际变更目前只有第一盏的历史记录，其余三盏只做过幂等 ACK。完整状态、操作记录与限制见 [欧普灯清单](LIGHTS.md)。
- 期间周期性监听到设备自身的发现/状态广播；它们不是写入成功的唯一依据。判定依据是事务匹配的直接 ACK（0）以及写入后查询到的灯端状态变化。
- 初始逆向轮次结束时第一盏曾有意留在 **开灯 / 128 / 4000 K**；当前状态以 [欧普灯清单](LIGHTS.md) 中的快照和实际 `query` 为准。如需关灯可运行 `power --value 0`；直接调用需要显式写操作，`discover`、`query` 不会改变灯状态。
