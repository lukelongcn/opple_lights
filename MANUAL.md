# opple_lights · 欧普天境吸顶灯局域网控制命令手册

适用对象：本工作区中已授权测试的第一盏欧普天境吸顶灯 **`192.168.31.146` / `0x29070004`**。  
编写与验证日期：2026-12-19（Asia/Shanghai）。  
实现方式：纯本地 UDP，无云端账号、token、手机 App 运行实例或第三方 Python 包。

> 本手册面向命令执行。协议字段、逆向依据与实测证据见[技术报告](README.md)；日常控制只需要本手册和[控制器脚本](scripts/opple_control.py)。
> 当前已发现并授权的四盏欧普灯的身份表、最新已知状态、验证矩阵与证据见[欧普灯清单](LIGHTS.md)；第二盏的专项记录见[第二盏灯记录](SECOND_LIGHT.md)。本手册以第一盏为默认身份，通用参数、输出判读和故障排查同样适用于其他三盏。

---

## 1. 最短可用流程

打开终端，先进入工作区；只需执行一次 `cd`：

```bash
cd /Users/luke/Documents/deepseek-harness/default-workspace
```

推荐直接提供这盏灯的固定身份，省去发现广播：

```bash
# 只读：查询灯具上报的实际状态
python3 opple_lights/scripts/opple_control.py query \
  --mac-hex 88a68d37cb2e --device-id 4754860 --wait 5

# 关灯
python3 opple_lights/scripts/opple_control.py power --value 0 \
  --mac-hex 88a68d37cb2e --device-id 4754860 --wait 5

# 开灯
python3 opple_lights/scripts/opple_control.py power --value 1 \
  --mac-hex 88a68d37cb2e --device-id 4754860 --wait 5
```

命令成功时退出码为 `0`，并输出灯具的直接应答。关灯应看到 `"ack_code": 0`，再查询应看到 `"power_on": 0`；开灯对应 `"power_on": 1`。

> 也有人习惯不写 `--mac-hex` / `--device-id`：脚本会先自动发现。实测发现路径在灯具长时间空闲后可能偶发无应答，而使用已知身份直接单播更稳定，因此日常操作推荐上面的显式写法。

---

## 2. 安全与适用边界

1. **只控制已授权的灯。** 默认目标是 `192.168.31.146`；不要把脚本指向邻居、访客或不属于你的设备。
2. **写入立即生效。** `power`、`brightness`、`cct` 会立刻改变真实灯光；`query`、`discover` 是只读操作。
3. **这是局域网内的固定密钥异或混淆，并非强加密认证。** 仅在有信任边界的家庭/实验室局域网使用，不要把 UDP `55001` 暴露到公网。
4. **已实测的功能**：开灯、关灯、原始亮度 `64` 和 `128`、色温 `3500 K` 和 `4000 K`、状态查询、自动/显式发现。
5. **未测试的功能**：重启、配网、固件升级、恢复出厂设置、情景模式、分组控制、改造硬件等。本脚本也没有提供这些命令。
6. **不保证通用。** 协议在官方 `com.opple.smarthome` 5.8.0 与目标 `0x29070004` 上还原并验证；其他型号、其他固件可能不同。不要因为同为欧普 Wi-Fi 灯就假定兼容。
7. `brightness` 的原始值不是百分比字段；手册只把实测过的 `64`、`128` 作为命令示例，不对全部数值做未经验证的换算。`cct` 仅实测 `3500 K`、`4000 K`，没有逐个验证边界值。
8. 未验证“灯已关闭时仅发送亮度或色温会不会自动唤醒”。稳妥流程是：**先开灯 → 再调亮度/色温 → 查询确认**。

---

## 3. 环境、身份与文件

### 3.1 已实测的运行环境

| 项目 | 本次实测值 |
|---|---|
| 主机系统 | macOS 13.7.8 |
| Python | 3.12.3（需要 Python 3.10 或更新；仅用标准库） |
| 主机网络 | `en0`，`192.168.31.21/24` |
| 默认目标 | `192.168.31.146`，UDP `55001` |
| 目标 MAC | `88:a6:8d:37:cb:2e`（命令行写 `88a68d37cb2e`） |
| 设备号 | `4754860` 十进制，即 `0x00488dac` |
| 发现的型号信息 | `ProductClass=0x2907`、`ProductSku=4` → `0x29070004`；ProjectCode `2030`；描述 `Digt_CB2E` |

本机 IP 与目标默认值写在脚本的 `LOCAL`、`TARGET` 常量中；它们对应当前测试环境。只在两者之一变化时才需要相应选项，见第 4 节。

### 3.2 安装与依赖

无需 `pip install`、虚拟环境、Home Assistant、root 或 `sudo`。需要：

- `python3` 可在 `PATH` 中找到；
- 从工作区根目录运行，或使用脚本绝对路径；
- [opple_control.py](scripts/opple_control.py) 与 [opple_v2.py](scripts/opple_v2.py) 保持在同一个 `opple_lights/scripts` 目录（前者导入后者）；
- 本机与灯处于可互相访问的同一局域网，通常为同一 `/24`；
- 本机 UDP `55001` 未被其他进程占用；
- 如果启用了会拦截入站流量的主机防火墙/安全软件，应允许 `python3` 接收本地 UDP，或至少允许 UDP `55001` 的应答。

脚本会绑定 `0.0.0.0:55001` 接收应答；不需要手工 `nc`、`tcpdump` 或路由器端口转发。

### 3.3 文件地图

| 文件 | 用途 |
|---|---|
| [README.md](README.md) | 协议逆向、帧结构、理论依据、验证矩阵与限制 |
| [scripts/opple_control.py](scripts/opple_control.py) | 日常使用的控制器：发现、查询、开关、亮度、色温 |
| [scripts/opple_v2.py](scripts/opple_v2.py) | 被控制器导入的底层库：构造帧、CRC-16/XMODEM、发现帧与十六进制显示 |
| [evidence/control-matrix.json](evidence/control-matrix.json) | 写入与随后查询的原始验证数据 |
| [evidence/off-test-state.json](evidence/off-test-state.json) | 关灯后 `power_on=0` 的原始状态 |
| [evidence/on-test-state.json](evidence/on-test-state.json) | 随后开灯 `power_on=1` 的原始状态 |
| [scripts/udp_scan.py](scripts/udp_scan.py)、[scripts/udp_paced_scan.py](scripts/udp_paced_scan.py) | 前期只读端口排查工具，不是日常控灯所需 |
| [../.dsh/skills/opple-lights/SKILL.md](../.dsh/skills/opple-lights/SKILL.md) | DSH skill：面向代理的控灯入口与安全约束 |

---

## 4. 命令语法与参数

```text
python3 opple_lights/scripts/opple_control.py [选项] <动作>
```

`<动作>` 必选且只能选一个：`discover`、`query`、`power`、`brightness`、`cct`。

| 参数 | 默认值 | 说明 |
|---|---|---|
| `-h`, `--help` | — | 显示内置帮助并退出，不访问网络 |
| `discover` | — | 只读发现，列出设备身份；不改变灯 |
| `query` | — | 只读查询，读取灯上报的电源、亮度、色温 |
| `power` | — | 开关写入，必须配合 `--value` |
| `brightness` | — | 普通亮度写入，必须配合 `--value` |
| `cct` | — | 普通色温写入，必须配合 `--value` |
| `--value 整数` | 无 | `power`：`0` 关 / `1` 开；`brightness`：`2..255`；`cct`：`1800..12000` 开尔文；`query`/`discover` 不使用 |
| `--target IP` | `192.168.31.146` | 灯的单播 IPv4 地址；IP 变化时改这里 |
| `--local-ip IP` | `192.168.31.21` | 本机参与局域网的 IPv4；也用于识别发给本机的直接应答；本机地址变化时改这里 |
| `--mac-hex HEX` | 无 | 跳过发现所需的本机已知灯 MAC，推荐 `88a68d37cb2e`；也容忍冒号/短横线 |
| `--device-id 整数` | 无 | 跳过发现所需的本机已知灯设备号 `4754860`；支持 Python 整数写法如 `0x488dac`；必须与 `--mac-hex` 同时给出 |
| `--src-obj-id 整数` | `0` | 请求中的 SrcObjectID0 原始调试参数；`0` 是全部实测成功命令使用的值，正常无需更改 |
| `--wait 秒` | `3.0` | 等待应答的秒数；网络慢时建议 `5` 或更大 |
| `--show-frames` | 关闭 | 在普通输出前打印待发送的明文帧与线上异或帧的十六进制转储；只打印发送帧 |
| `--out 路径` | 不保存 | 将**完整**结果写入 JSON；父目录必须已存在；会覆盖同名文件 |

### 4.1 `--wait` 的实际含义

- `discover`：收到首个有效发现应答就立即返回，`--wait` 是最大等待上限。
- `power` / `brightness` / `cct` / `query`：`send_action()` 会在整个 `--wait` 窗口内持续监听，收集直接应答；即使应答很早到达，也会继续监听到窗口结束。因此增大 `--wait` 会增加每条命令的耗时。
- 初始实测局域网 RTT 偶有数百毫秒，且晨间只靠广播曾发现失败；建议日常 `--wait 5`，故障时先尝试 `8`～`10`。
- 没有收到匹配的直接应答时，脚本在标准错误输出 `error: lamp did not return a confirmed success response` 并以 `1` 退出；`--out`（若给出）仍会保存已收到的原始结果。

### 4.2 退出码与成功条件

| 退出码 | 含义 |
|---|---|
| `0` | `discover` 收到有效发现应答；`query` 收到并解析出 `state`；写动作收到匹配的动作应答且 `ack_code == 0` |
| `1` | 发现超时、参数/取值范围不合法、端口绑定等运行错误，或动作没有得到入脚本所判定的明确成功应答 |

因此自动化时既应检查退出码，也可检查 `--out` JSON 中的 `replies`、`ack_code`、`state`、`transaction_matches`。只有观察到 `ack_code: 0` 才把写动作当成功；拿不准时再发 `query` 看灯端状态是否真的改变。

### 4.3 为长命令设置当前终端快捷函数（可选）

以下兼容 macOS 默认 `zsh` 与 `bash`。变量和函数只在当前终端会话有效，新开终端需重新定义；也可以始终使用第 1 节的完整命令。

```bash
cd /Users/luke/Documents/deepseek-harness/default-workspace
export PYTHONDONTWRITEBYTECODE=1
export LAMP_IP=192.168.31.146
export LAMP_MAC=88a68d37cb2e
export LAMP_ID=4754860

opple() {
  python3 opple_lights/scripts/opple_control.py --target "$LAMP_IP" "$@"
}
```

`PYTHONDONTWRITEBYTECODE=1` 仅避免生成 `__pycache__`，不是运行所必需。后续示例中的 `opple` 均指这个函数；若不想定义，可把每一处 `opple` 换回 `python3 opple_lights/scripts/opple_control.py`。

显式身份参数 `--mac-hex "$LAMP_MAC" --device-id "$LAMP_ID"` 可以重复写在每条命令上；也可用第 8.2 节的 `opple-known` 包装。

---

## 5. 发现设备：`discover`

### 5.1 执行

不定义快捷函数时的完整命令：

```bash
PYTHONDONTWRITEBYTECODE=1 python3 opple_lights/scripts/opple_control.py discover \
  --target 192.168.31.146 --local-ip 192.168.31.21 --wait 8 \
  --out /tmp/opple-discovery.json
```

使用快捷函数时：

```bash
opple discover --wait 8 --out /tmp/opple-discovery.json
```

这是只读操作。脚本同时向定向子网广播和灯的单播地址发出发现帧；只有源 IP 为 `--target`、UDP 源端口为 `55001`、消息类型为 `0x02020000` 的应答会被接受。

### 5.2 预期输出（字段节选）

```json
{
  "header": {
    "src_ip": "192.168.31.146", "src_port": 55001,
    "dst_ip": "192.168.31.255", "dst_port": 55001,
    "l2_type": 1010, "l3_version": 10101, "serv_type": 0,
    "proto": 4, "msg_type": 33685504, "msg_len": 87
  },
  "device": {
    "class_sku": "0x29070004",
    "mac": "88:a6:8d:37:cb:2e",
    "device_id": 4754860,
    "version": 2866,
    "local_ip": "192.168.31.146",
    "local_port": 55001,
    "desc": "Digt_CB2E",
    "project_code": 2030
  },
  "raw_hex": "…187 字节应答的完整十六进制，略…"
}
```

关键判读：

- `header.msg_type = 33685504 = 0x02020000`：发现应答。
- `device.class_sku = "0x29070004"`：与目标天境灯一致。
- `device.mac = "88:a6:8d:37:cb:2e"`：创建设备身份时用无冒号小写 `88a68d37cb2e`。
- `device.device_id = 4754860`：控制帧的 `DstObjectID0` 和 CLI 的 `--device-id`。
- `device.local_ip` / `local_port`：灯具自报的局域网地址；默认仍是 `.146:55001`。
- `version=2866` 是协议应答携带的原始数值；不要直接把它当成截图中某个固件版本字符串。
- `raw_hex` 是 187 字节完整原始应答；正常发现不应改写灯状态。
- 若指定 `--out`，文件的顶层就是上面的 `header`、`device`、`raw_hex`；同时标准输出仍打印同一 JSON。
- 最新脚本支持 `discover --out`。如果使用旧副本，旧版可能只打印到终端，此时可改用 shell 重定向 `> /tmp/discovery.json`。

### 5.3 发现超时怎么办

```text
RuntimeError: lamp did not answer Opple v2 discovery
```

这是发现超时，不代表刚才发过写命令，也不是灯一定离线。按顺序做：

1. `ping -c 3 192.168.31.146`、`arp -n 192.168.31.146` 检查 IP 是否仍指向 `88:a6:8d:37:cb:2e`。
2. 重新运行 `opple discover --wait 8` 或 `--wait 10`。当前脚本已同时发广播与单播；本次编写手册时，仅广播的旧实现于晨间超时，而单播探测和直接控制成功，故脚本已加强。
3. 如果发现仍不稳定但 ping 正常，**不需要先发现才能控灯**：用已知的 `--mac-hex 88a68d37cb2e --device-id 4754860` 直接执行第 6 节查询或第 7 节开关。我们多次在未知广播状态下由显式身份成功查询/控制。
4. 只有 IP、MAC 或设备号已变化时才必须重新发现；灯重置后缓存身份可能失效。

---

## 6. 查询实际状态：`query`

### 6.1 执行

```bash
opple query --mac-hex "$LAMP_MAC" --device-id "$LAMP_ID" --wait 5
```

完整独立写法：

```bash
python3 opple_lights/scripts/opple_control.py query \
  --mac-hex 88a68d37cb2e --device-id 4754860 --wait 5 \
  --out opple_lights/evidence/my-state.json
```

`query` 是只读操作，不传 `--value`。它使用动作码 `0x030F0000`、空正文。

### 6.2 预期输出

下面是实测到开灯状态时的真实内容（`payload_hex` 已完整保留）：

```json
{
  "action": "query",
  "value": null,
  "device": "192.168.31.146 (88a68d37cb2e)",
  "replies": [
    {
      "msg_type": "0x03100000",
      "length": 204,
      "state": {
        "power_on": 1,
        "brightness": 128,
        "color_temperature_kelvin": 4000,
        "payload_hex": "00018001ffffff0fa00fa0fc8000fc0eba0e3800059046194388059146194388056eb9e6bd88059143880591461943880591461943c755dd03304488040000000000000000000001fe000fa064010064"
      }
    }
  ]
}
```

关灯后同一查询的 `state` 开头变为：

```json
{
  "power_on": 0,
  "brightness": 128,
  "color_temperature_kelvin": 4000,
  "payload_hex": "00008001ffffff…随其他字段变化，略…"
}
```

### 6.3 字段解释

| 字段 | 含义 |
|---|---|
| `action` | `"query"` |
| `value` | 查询命令没有取值，因此为 `null` |
| `device` | 目标 IP 与用于异或解密的 MAC；显示的是传入的 `--mac-hex` 文本 |
| `replies` | 只收录来自目标、发往本机、`Proto=4`、`DstObjectType=0` 的直接应答；通常正好 1 条 |
| `msg_type` | 查询应答固定为 `0x03100000` |
| `length` | 完整 UDP 载荷长度 204 字节（124 字节帧头 + 80 字节加密正文） |
| `state.power_on` | 灯具上报的实际电源：`1` 开，`0` 关 |
| `state.brightness` | 灯具上报的原始亮度值；实测命令 `64` → 查询 `64`，`128` → 查询 `128` |
| `state.color_temperature_kelvin` | 灯具上报的色温，开尔文；实测 `3500`、`4000` |
| `state.payload_hex` | 80 字节状态正文经 MAC 异或解密后的完整十六进制，保留作诊断 |

使用 `--out` 时，文件比终端摘要更详细：每条直接应答还含 `header`（解析后的全部帧头）、`len`、`raw_hex`（线上原始字节）、`decrypted_payload_hex`、`transaction_matches`、`state`。顶层还含 `request_plain_hex`、`request_wire_hex`、`request_body_hex`、`tx_epoch`、`action_name`、`value`、`mac`、`device_id`。

如果 `replies` 为空且退出码 `1`，说明脚本没有在等待窗口内拿到被认可的直接状态应答；不要把它当作“灯已关”。

---

## 7. 开关灯：`power`

### 7.1 关灯

```bash
opple power --value 0 --mac-hex "$LAMP_MAC" --device-id "$LAMP_ID" --wait 5 \
  --out opple_lights/evidence/off-test-power.json
```

随后立刻用只读查询确认：

```bash
opple query --mac-hex "$LAMP_MAC" --device-id "$LAMP_ID" --wait 5 \
  --out opple_lights/evidence/off-test-state.json
```

预期关灯应答：

```json
{
  "action": "power",
  "value": 0,
  "device": "192.168.31.146 (88a68d37cb2e)",
  "replies": [
    {
      "msg_type": "0x03120000",
      "length": 125,
      "ack_code": 0
    }
  ]
}
```

预期查询 `state` 的关键字段：

```json
{"power_on": 0, "brightness": 128, "color_temperature_kelvin": 4000}
```

本次关灯实测：亮度与色温设置保持不变。2026-12-19 晨间再次测试关灯，直接应答 `ack_code=0`，查询确认 `power_on=0`。原始证据见[关灯应答](evidence/off-test-power.json)与[关灯状态](evidence/off-test-state.json)。

### 7.2 开灯

```bash
opple power --value 1 --mac-hex "$LAMP_MAC" --device-id "$LAMP_ID" --wait 5 \
  --out opple_lights/evidence/on-test-power.json

opple query --mac-hex "$LAMP_MAC" --device-id "$LAMP_ID" --wait 5 \
  --out opple_lights/evidence/on-test-state.json
```

写命令的终端输出同样为 `msg_type: "0x03120000"`、`length: 125`、`ack_code: 0`，区别是请求的 `value` 为 `1`。随后查询 `state.power_on` 应为 `1`。本次实测恢复为开灯、亮度 `128`、色温 `4000 K`；证据见[开灯应答](evidence/on-test-power.json)与[开灯状态](evidence/on-test-state.json)。

### 7.3 判定规则

- 请求外层动作码 `0x03110000`；正文 1 个字节，`00` 关、`01` 开，再用 MAC 异或。
- 灯具直接应答类型 `0x03120000`，解密后正文 `00` 表示成功；脚本把它显示为 `"ack_code": 0`，并核对事务号。
- `--value` 只接受 `0` 或 `1`。其他值被参数校验拒绝，不发送报文。
- 直接应答 `ack_code=0` 是动作已被接受的证据；若要证明灯端最终状态，再 `query` 看 `power_on` 是否随之改变。本手册的验证同时保留了两种证据。
- 用 `power --value 0` 可随时关灯；恢复常用状态用第 10 节。

---

## 8. 调节亮度与色温

> 推荐顺序：`power --value 1` 开灯 → `brightness` / `cct` → `query`。下面的写入在灯开启时验证；关闭状态下是否会点亮或只更新偏好未被作为既定结论。

### 8.1 普通亮度：`brightness`

把亮度调暗到原始值 `64`（本次实测）：

```bash
opple brightness --value 64 --mac-hex "$LAMP_MAC" --device-id "$LAMP_ID" --wait 5 \
  --out opple_lights/evidence/brightness-64.json

opple query --mac-hex "$LAMP_MAC" --device-id "$LAMP_ID" --wait 5
```

预期写入应答：

```json
{
  "action": "brightness",
  "value": 64,
  "device": "192.168.31.146 (88a68d37cb2e)",
  "replies": [{"msg_type": "0x03140000", "length": 125, "ack_code": 0}]
}
```

随后查询应看到电源仍为 `1`，`brightness` 变为 `64`。

调回原始值 `128`：

```bash
opple brightness --value 128 --mac-hex "$LAMP_MAC" --device-id "$LAMP_ID" --wait 5
opple query --mac-hex "$LAMP_MAC" --device-id "$LAMP_ID" --wait 5
```

预期应答 `msg_type: "0x03140000"`、`ack_code: 0`；查询 `brightness: 128`。

说明：

- CLI 允许 `2..255` 的整数原始值，源自厂商动作定义；**实际闭环只验证了 `64` 与 `128`**。未逐个测试边界值，不宣称所有值的外观效果或线性百分比。
- 请求动作码 `0x03130000`，正文 1 字节原始亮度；例如 `64=0x40`，与首个 MAC 密钥字节 `0x88` 异或后线上正文为 `0xc8`。应答类型 `0x03140000`，解密后 `00` 成功。
- `--value 1`、`0`、负数或大于 `255` 会被脚本拒绝。
- 本次从 `128 → 64 → 128` 写入后查询读到相同的数值变化。完整记录见[控制矩阵](evidence/control-matrix.json)。

### 8.2 普通色温：`cct`

调至 `3500 K`（实测）：

```bash
opple cct --value 3500 --mac-hex "$LAMP_MAC" --device-id "$LAMP_ID" --wait 5 \
  --out opple_lights/evidence/cct-3500.json

opple query --mac-hex "$LAMP_MAC" --device-id "$LAMP_ID" --wait 5
```

预期写入应答：

```json
{
  "action": "cct",
  "value": 3500,
  "device": "192.168.31.146 (88a68d37cb2e)",
  "replies": [{"msg_type": "0x031C0000", "length": 125, "ack_code": 0}]
}
```

随后查询应看到 `color_temperature_kelvin: 3500`，电源与亮度保持 `1`、`128`。

恢复到 `4000 K`（实测）：

```bash
opple cct --value 4000 --mac-hex "$LAMP_MAC" --device-id "$LAMP_ID" --wait 5
opple query --mac-hex "$LAMP_MAC" --device-id "$LAMP_ID" --wait 5
```

预期 `ack_code: 0`，查询色温恢复 `4000`。

说明：

- 请求动作码 `0x031B0000`，正文为 2 字节大端无符号开尔文数；例如 `3500=0x0dac`、`4000=0x0fa0`。应答类型 `0x031C0000`。
- 脚本按公开 MIoT 规格允许整数 `1800..12000 K`，范围外由参数校验拒绝；**本地控制只实测 `3500` 与 `4000 K`**。没有实测极暖/极冷边界的表现，也未证明云端的全部情景限制。
- 色温不是亮度。两者分别用 `cct`、`brightness`，互不混淆。

---

## 9. 保存结果、帧诊断与自动化

### 9.1 普通输出与 `--out` 的区别

- 不加 `--out`：只向标准输出打印适合人读的摘要 JSON（见各节示例），不改动磁盘。
- 加 `--out FILE`：仍打印摘要，同时向 `FILE` 写入完整诊断 JSON（包含请求纯文本帧/线上帧、每个收到的直接应答的原始字节、解密正文、解析后的帧头与事务号匹配情况）。
- `discover --out FILE` 写入完整的 `header`、`device`、`raw_hex` 对象。
- 父目录必须存在；文件已存在会被覆盖。建议先 `mkdir -p opple_lights/evidence`（本工作区已有）。
- **保存失败不等于控制失败。** 例如报文已通过 UDP 发出后才发现输出路径不可写，真实灯光可能已经改变。此时看退出错误，再运行只读 `query` 判断灯端实际状态，不要盲目重复写入。
- 日志中包含 MAC、IP、设备号与原始流量，但不包含云端凭据或 token。分享前仍建议按自己的隐私要求删减。

### 9.2 `--show-frames`：查看将要发出的字节

只读查询也可以安全地观察帧：

```bash
opple query --mac-hex "$LAMP_MAC" --device-id "$LAMP_ID" --wait 5 --show-frames
```

它先打印 `TX plain:` 与 `TX wire:` 两段十六进制转储，然后打印正常 JSON 摘要。查询正文为空，所以这两个帧的 124 字节头相同；写入亮度或开关时，末尾正文字节会不同，例如开灯明文正文 `01` 对应线上 `89`，关灯明文 `00` 对应线上 `88`。

注意：`--show-frames` 会把非 JSON 文本混入标准输出。若要交给 `jq`/Python 解析，不要同时加这个开关；使用 `--out FILE` 读取纯 JSON 文件更稳。它只显示**发送**帧，不转储接收的原始帧；接收原始帧在 `--out` 的 `replies[].raw_hex` 与 `decrypted_payload_hex`。

### 9.3 一个推荐的单次操作模板

```bash
opple power --value 0 \
  --mac-hex "$LAMP_MAC" --device-id "$LAMP_ID" --wait 5 \
  --out opple_lights/evidence/off-now.json
rc=$?
if [ "$rc" -eq 0 ]; then
  echo "灯具已明确确认关灯动作"
  opple query --mac-hex "$LAMP_MAC" --device-id "$LAMP_ID" --wait 5 \
    --out opple_lights/evidence/after-off-now.json
else
  echo "未确认成功，退出码 $rc；不要假定灯已经关闭" >&2
fi
```

`--out` 文件会覆盖同名旧文件；若要长期保留不同测试，给每次运行取不同文件名或带日期时间。脚本不自动轮转日志。

### 9.4 可选的只读解析示例（需已加 `--out`）

```bash
opple query --mac-hex "$LAMP_MAC" --device-id "$LAMP_ID" --wait 5 \
  --out /tmp/opple-state.json

python3 - <<'PY'
import json
j = json.load(open('/tmp/opple-state.json'))
states = [r['state'] for r in j['replies'] if 'state' in r]
if not states:
    raise SystemExit('没有得到灯端状态')
s = states[0]
print('电源:', '开' if s['power_on'] == 1 else ('关' if s['power_on'] == 0 else s['power_on']))
print('亮度原始值:', s['brightness'])
print('色温:', s['color_temperature_kelvin'], 'K')
PY
```

### 9.5 底层输出字段速查（`--out`）

| 路径 | 含义 |
|---|---|
| `request_plain_hex` | 异或前的完整待发送帧（124 字节头 + 明文正文） |
| `request_wire_hex` | 实际 `sendto` 的线上帧（偏移 124 起已按 MAC 异或） |
| `request_body_hex` | 动作明文正文的十六进制；写动作如开灯 `01`、关灯 `00`、亮度 `64` 为 `40`，查询为空串 `""` |
| `action` / `action_name` / `value` | 十进制数值动作码（如开关 `51445760 = 0x03110000`）、动作名称与取值；读输出时 `action_name` 和 `msg_type` 更直观 |
| `mac` / `device_id` | 本次加解密与寻址所用身份 |
| `tx_epoch` | 发送时的 Unix 秒数，便于对齐时间线 |
| `replies[].header` | 设备直接应答的已解析帧头，包括源/目的 IP、端口、类型、Proto、事务号等 |
| `replies[].raw_hex` | 应答线上原始字节，保留未解密正文 |
| `replies[].decrypted_payload_hex` | 用灯 MAC 异或解密出的直接应答正文；短 ACK 为 `00`；查询为 80 字节 |
| `replies[].ack_code` | 成功 ACK 的小整数码；已验证 `0` |
| `replies[].state` | `power_on`、`brightness`、`color_temperature_kelvin`、`payload_hex` |
| `replies[].transaction_matches` | 应答事务号是否等于本次请求事务号 |

`replies` 会刻意过滤掉源 IP 不是目标、广播发现、`Proto=3` 的通用广播等非本次直接应答；日常成功结果通常只含一条 125 字节 ACK 或 204 字节查询结果。判断动作是否生效请依据这一直接应答，不要依据偶尔听到的无关广播数量。

---

## 10. 常用操作处方与恢复

以下都使用第 4.3 节的 `opple` 函数及环境变量。

### 10.1 只检查，不改灯

```bash
opple query --mac-hex "$LAMP_MAC" --device-id "$LAMP_ID" --wait 5
```

看 `replies[0].state.power_on`、`brightness`、`color_temperature_kelvin`。

### 10.2 离开房间前关灯

```bash
opple power --value 0 --mac-hex "$LAMP_MAC" --device-id "$LAMP_ID" --wait 5
```

### 10.3 开灯并恢复到本次验证过的常用状态

```bash
opple power --value 1 --mac-hex "$LAMP_MAC" --device-id "$LAMP_ID" --wait 5
opple brightness --value 128 --mac-hex "$LAMP_MAC" --device-id "$LAMP_ID" --wait 5
opple cct --value 4000 --mac-hex "$LAMP_MAC" --device-id "$LAMP_ID" --wait 5
opple query --mac-hex "$LAMP_MAC" --device-id "$LAMP_ID" --wait 5
```

最后一条预期读到 `power_on: 1`、`brightness: 128`、`color_temperature_kelvin: 4000`。这三项是本手册实测并有意恢复到的状态；它们不是对用户原厂默认值的断言。

### 10.4 定义总是跳过发现的快捷函数（可选）

```bash
opple-known() {
  opple "$@" --mac-hex "$LAMP_MAC" --device-id "$LAMP_ID" --wait 5
}
opple-known query
opple-known power --value 0
opple-known power --value 1
opple-known brightness --value 64
opple-known brightness --value 128
opple-known cct --value 3500
opple-known cct --value 4000
```

此写法把 `--wait 5` 固定为 5 秒。若命令输出提示参数冲突，按第 4 节检查：`--mac-hex` 与 `--device-id` 必须成对出现；`discover` 不需要身份参数。

### 10.5 只想重新确认设备身份

```bash
opple discover --wait 8
```

只读，不改灯。

---

## 11. 故障排查

| 现象/报错 | 可能原因 | 建议命令/处理 |
|---|---|---|
| `RuntimeError: lamp did not answer Opple v2 discovery`，退出码 `1` | 广播/应答瞬时丢失、无线休眠延迟、设备地址/网络变化、端口占用 | 先 `ping -c 3 192.168.31.146`、`arp -n 192.168.31.146`。重试 `opple discover --wait 8`。当前脚本已同时发送广播与单播；仍无发现但 ping 正常时，直接用 `--mac-hex 88a68d37cb2e --device-id 4754860` 控制/查询。只有身份改变才必须先重新发现 |
| ping 不通，或 ARP 不再是 `88:a6:8d:37:cb:2e` | 灯断电/墙壁开关断开、离开 Wi-Fi、DHCP 换了 IP、设备重置 | 检查供电与 Wi-Fi；查询路由器租约找到新 IP 后以 `--target 新IP` 和发现确认。若 MAC/设备号也变了，旧身份不可用 |
| `error: lamp did not return a confirmed success response`，退出码 `1`，`--out` 中 `replies: []` | 等待窗太短、UDP 丢包、本机 IP/子网不匹配、防火墙拦截、目标离线、使用了错误身份 | 检查 `--target`/`--local-ip`；先 `ping`；把 `--wait` 增到 `8`；重跑只读 `query` 或重新 `discover`。不要把空 `replies` 当成功；若写命令结果不确定，以查询到的灯端状态为准 |
| `ack_code` 存在但不是 `0` | 设备拒绝/参数不被接受；目前只验证了成功值 `0`，未建立全部错误码表 | 不重复盲写；先 `query` 看状态，核对动作码、值范围与型号。必要时恢复为已知状态并查看厂商信息 |
| `brightness must be 2..255` | `--value` 缺失或越界；`power` 不接受在这个动作里 | 用整数 `2..255`；实测可用例如 `64`、`128`。`power` 只接受 `0`/`1`，须用 `--value` 显式给出 |
| `cct value must be 1800..12000 kelvin` / `--value required` | 色温取值缺失、越界或非整数 | 传整数开尔文，例如 `3500`、`4000`；实测仅这两个值，边界未实测 |
| `--mac-hex and --device-id must be supplied together…` | 只提供了身份两参数之一 | 两者同时给出，或两者都省略让脚本自动发现 |
| `OSError: [Errno 48] Address already in use`（或绑定失败） | 本机 UDP `55001` 被另一个控制器、监听器或残留测试进程占用 | 停止自己的占端口进程；macOS 可用 `lsof -nP -iUDP:55001` 查看。不要随意杀未知进程；确保前一个会长期监听的本脚本已退出。`SO_REUSEADDR` 已设置，但两个程序争抢同一单播接收仍可能异常 |
| `PermissionError` / 防火墙提示 / ping 正常但总没有应答 | 无权限绑定端口、入站 UDP 被安全软件阻止、用了错误网络接口 | 一般无需 root；在“系统设置 → 网络/防火墙”允许 `python3` 或本地 UDP。关闭不需要的 VPN/隧道或将灯与本机接到同一信任 LAN。不要为此把控制端口映射到公网 |
| 能发现但控制无直接 ACK | 传了错误的目标/MAC/设备号、灯换了 IP、型号不匹配、旧脚本副本 | 用最新 `opple_lights/scripts/opple_control.py`；重新 `discover` 对照三个身份字段；只对目标 `0x29070004` 按本手册操作 |
| `--out` 报 `FileNotFoundError` / `IsADirectoryError` / 权限错误 | 父目录不存在、路径是目录或不可写 | 先 `mkdir -p` 目标父目录或换可写路径。若这是写动作后报错，控制可能已生效，先 `query` 别再盲发 |
| 标准输出不是纯 JSON，解析失败 | 使用了 `--show-frames`，或 shell 把其他消息一起重定向 | `--show-frames` 的十六进制前缀是给人看的；自动化只用 `--out FILE` 的 JSON 文件，或去掉该开关 |
| `python3: command not found` / 语法错误 | Python 缺失或版本过旧 | 确认 `python3 --version` ≥ 3.10；本机实测 3.12.3；不需要安装任何 pip 包 |

### 11.1 何时应该重新发现

- 灯具被重置、换 Wi-Fi、路由器重新分配了 IP；
- `ping`/ARP 显示目标 IP 不再对应已知 MAC；
- 显式身份命令连读查询也不再得到直接应答，而 `ping` 可达新地址；
- 需要确认发现应答字段是否仍为 `0x29070004`。

### 11.2 出问题时恢复已知状态

只要 `query` 仍能返回 `state`，按第 10.3 节顺序执行即可回到开灯、亮度 `128`、色温 `4000 K`。若写命令不确定是否生效，先查询；若通信完全不通，先检查供电/网络，不要连续快速重发。

---

## 12. 可选的低层诊断命令

正常控灯不需要本节。仅供研究复现或在授权范围内重新观察原始帧。

### 12.1 直接查看原始发现帧/应答

```bash
cd /Users/luke/Documents/deepseek-harness/default-workspace
PYTHONDONTWRITEBYTECODE=1 python3 opple_lights/scripts/opple_v2.py \
  --dst 192.168.31.146 --bind-port 55001 --wait 3
```

会发送一个 124 字节的新版发现请求、十六进制转储请求与收到的应答；实测收到 3 个来自目标的 187 字节应答。`--bind-port 55001` 是必要的，否则收不到回包。该工具仅发现，不能单独下发开/关。`opple_control.py` 日常不需要 `opple_v2.py` 的命令行模式，只导入其函数。

### 12.2 完整 UDP 端口调查（耗时、仅研究）

```bash
PYTHONDONTWRITEBYTECODE=1 python3 opple_lights/scripts/udp_paced_scan.py 192.168.31.146 \
  --out /tmp/opple-udp-scan.json
```

该工具属于最初排查阶段：完整扫描耗时约十余分钟，会发送大量只读探测并触发 ICMP 端口不可达；只应用于自己的灯。实测 65534 个非 `55001` UDP 端口全部拒绝，`55001` 是唯一静默候选。不要把 `udp_scan.py` 当作日常命令，也不要对不属于自己的主机运行扫描。

---

## 13. 已验证证据索引

| 证据 | 说明 |
|---|---|
| [control-matrix.json](evidence/control-matrix.json) / [可读日志](evidence/control-matrix.txt) | 关灯→查询、开灯→查询、亮度64→查询、亮度128→查询、色温3500→查询、恢复4000→查询的 ACK、请求/应答字节及灯端状态 |
| [off-test-power.json](evidence/off-test-power.json)、[off-test-state.json](evidence/off-test-state.json) | 晨间单独关灯测试：ACK `0`；随后 `power_on=0`，亮度/色温保留 |
| [on-test-power.json](evidence/on-test-power.json)、[on-test-state.json](evidence/on-test-state.json) | 随后开灯测试：ACK `0`；灯端 `power_on=1`、`brightness=128`、`4000 K` |
| [discovery.json](evidence/discovery.json) | 发现请求的解析结果与原始应答 |
| [udp-all-ports.json](evidence/udp-all-ports.json) | 只读全端口 UDP 排查汇总 |
| [技术报告](README.md) | 新版帧头偏移、CRC-16/XMODEM、MAC 异或、官方 App 的逆向链路及限制 |

本手册编写期间最后一次只读查询显示第一盏处于 **开灯、亮度原始值 128、色温 4000 K**；之后四盏的最新已知状态和操作记录见 [LIGHTS.md](LIGHTS.md)，实际状态以运行 `opple query` 的返回为准。
