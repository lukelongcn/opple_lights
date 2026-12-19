# 第二盏欧普灯（型号 `0x29010002`，`192.168.31.208`）局域网控制记录

验证日期：2026-12-19（Asia/Shanghai）。
结论：**现有 `opple_lights` 控制器可以直接控制这盏灯，无需修改协议实现。**
本记录只描述第二盏 `.208`；局域网内四盏已授权欧普灯的总表和全量验证见 [欧普灯清单](LIGHTS.md)。

## 身份与地址

| 项目 | 值 |
|---|---|
| 本次控制地址 | `192.168.31.208`，UDP `55001` |
| MAC | `90:7a:be:00:e9:bc`（命令行写 `907abe00e9bc`） |
| 设备号 | `4754861`，即 `0x00488dad` |
| 型号 | `0x29010002`（`ProductClass=0x2901`、`ProductSku=2`） |
| 发现描述 | `Digt_E9BC` |
| 协议版本值 | `1984` |
| ProjectCode | 未在本次发现应答中出现（应答正文 53 字节） |

本轮最初探测时 `.208` 暂时离线（ping 超时、ARP incomplete），稍后恢复上线。以下验证均基于它恢复在线后的应答。恢复后对它做了只读查询和可逆写入测试，最终状态与测试前一致。

## 协议兼容性

- 发现应答是同一套 `OppleLink/OppleNetwork/OppleSession/OppleAppHead` 帧，`MsgType=0x02020000`，总长 177 字节（帧头 124 字节 + 正文 53 字节）。
- 查询请求 `0x030F0000` / 应答 `0x03100000` 可用；本灯的查询应答为 191 字节，正文 67 字节（主灯为 204 字节、正文 80 字节）。现有解析器读取的前 9 字节字段仍有效：`payload[1]` 电源、`payload[2]` 原始亮度、`payload[7:9]` 大端色温。
- 写动作沿用原控制器动作码：开关 `0x03110000`、亮度 `0x03130000`、色温 `0x031B0000`；对应应答分别为 `0x03120000`、`0x03140000`、`0x031C0000`，成功 ACK 正文为 `00`。
- 载荷仍从偏移 124 起用 **本灯 MAC** 异或混淆；本次所有查询和写入均用 `907abe00e9bc` 完成。
- 本灯 MAC 的 OUI 是 `90:7a:be`，与第一盏及下方 `.110` 设备的 `88:a6:8d` 不同；仅凭 OUI 不能认灯，应以 UDP `55001` 上的 Opple v2 发现应答来确认。

## 本轮实测闭环

查询初始状态为 **开灯 / 亮度原始值 `255` / `5700 K`**。

| 操作 | 动作应答 | 随后只读查询 |
|---|---|---|
| 基线查询 | — | 开 / `255` / `5700 K` |
| 亮度写 `254` | `0x03140000`，`ack_code: 0` | 开 / **`254`** / `5700 K` |
| 恢复亮度 `255` | `0x03140000`，`ack_code: 0` | 开 / **`255`** / `5700 K` |
| 幂等开关写 `power=1` | `0x03120000`，`ack_code: 0` | — |
| 幂等色温写 `cct=5700` | `0x031C0000`，`ack_code: 0` | 开 / `255` / `5700 K` |

亮度 `255 → 254 → 255` 的灯端读回变化证明该灯的亮度写命令实际生效。初始验证时，开关和色温只做了与当前状态相同的幂等 ACK 测试。

后续按用户请求又做了实际状态切换，每次都用 `query` 读回：

| 操作 | 动作应答 | 随后只读查询 |
|---|---|---|
| 关灯 `power=0` | `0x03120000`，`ack_code: 0` | **关** / `255` / `5700 K` |
| 开灯 `power=1` | `0x03120000`，`ack_code: 0` | **开** / `255` / `5700 K` |
| 调暗到亮度 `230` | `0x03140000`，`ack_code: 0` | 开 / **`230`** / `5700 K` |
| 再调暗到亮度 `200` | `0x03140000`，`ack_code: 0` | 开 / **`200`** / `5700 K` |

因此这盏灯的开关实际切换、亮度实际变更和查询都已验证；色温仍只做过幂等 ACK，未验证实际变更。

## 可直接使用的命令

在工作区根目录运行；把 `--target`、`--mac-hex`、`--device-id` 一起给出即可跳过发现。写命令会立即改变真实灯光，执行后用 `query` 验证。

```bash
# 只读查询
python3 opple_lights/scripts/opple_control.py query \
  --target 192.168.31.208 --mac-hex 907abe00e9bc --device-id 4754861 --wait 5

# 开灯 / 关灯
python3 opple_lights/scripts/opple_control.py power --value 1 \
  --target 192.168.31.208 --mac-hex 907abe00e9bc --device-id 4754861 --wait 5
python3 opple_lights/scripts/opple_control.py power --value 0 \
  --target 192.168.31.208 --mac-hex 907abe00e9bc --device-id 4754861 --wait 5

# 亮度原始值 2..255（不是百分比）
python3 opple_lights/scripts/opple_control.py brightness --value 128 \
  --target 192.168.31.208 --mac-hex 907abe00e9bc --device-id 4754861 --wait 5

# 色温（开尔文）
python3 opple_lights/scripts/opple_control.py cct --value 4000 \
  --target 192.168.31.208 --mac-hex 907abe00e9bc --device-id 4754861 --wait 5

# 只读重新确认身份（IP 可能变化时）
python3 opple_lights/scripts/opple_control.py discover \
  --target 192.168.31.208 --wait 8
```

成功判据与主灯相同：写动作退出码 `0` 且 `ack_code: 0`，随后 `query` 的 `state` 才能作为灯端最终状态。见 [MANUAL.md](MANUAL.md) 第 4、6、7、8、11 节。

## 故障排查与地址变化

这盏灯在本轮最初探测时曾短暂离线，之后恢复。如果后续查询/控制无应答：

1. 先检查供电和 Wi-Fi；
2. 对 `192.168.31.208` 执行 `ping -c 3 192.168.31.208`、`arp -n 192.168.31.208`；
3. 若它换了 IP，对候选新 IP 运行上面的 `discover --target 新IP`，核对 `mac`、`device_id`、`class_sku`；只有 MAC/设备号变化时才需要更换控制身份，仅 IP 变化时更新 `--target` 即可；
4. 若需要固定地址，可在路由器上为该灯 MAC `90:7a:be:00:e9:bc` 设置 DHCP 保留地址。本轮未改动路由器配置。

## 后续发现的其他欧普灯

在最初 `.208` 暂时离线的时间窗内，曾于 `192.168.31.110` 发现另一盏欧普灯（型号 `0x29010001`）；后续全量扫描又在 `192.168.31.161` 发现第四盏（型号 `0x29010002`）。用户随后要求对局域网内其他欧普灯全部尝试本地控制，这两盏现已纳入授权清单。完整身份、控制验证矩阵和证据索引见 [欧普灯清单](LIGHTS.md)。

`.110` 的早期记录在 [extra-opple-110](evidence/extra-opple-110/)；`.161` 及四盏的本轮验证证据在 [all-lights-20261219](evidence/all-lights-20261219/)。

## 证据

- [发现应答](evidence/second-light-discovery.json)
- [测试前状态](evidence/second-light-state-before.json)
- [亮度 254 的 ACK](evidence/second-light-brightness-254.json) / [亮度 254 的查询](evidence/second-light-state-254.json)
- [亮度 255 的 ACK](evidence/second-light-brightness-255.json)
- [幂等开灯 ACK](evidence/second-light-power-on-ack.json) / [幂等色温 ACK](evidence/second-light-cct-5700-ack.json)
- [最终状态](evidence/second-light-state-final.json)
- [实际关灯 ACK](evidence/second-light-power-off.json) / [关灯后查询](evidence/second-light-state-off.json)
- [文档整理时的最新状态](evidence/all-lights-20261219/final-state-208.json)

## 边界

- 只操作 [欧普灯清单](LIGHTS.md) 中登记的已授权欧普灯；本灯目标为 `192.168.31.208`，不要把 `.110` 或 `.161` 的地址当作本灯地址。
- 已验证查询、亮度写和开关实际切换；色温只做了幂等 ACK。未测试重启、配网、升级、恢复出厂、情景、分组、广播控制或云端。
- 这是局域网固定密钥异或混淆，不是公网可用的安全认证；不要把 UDP `55001` 暴露到公网。

截至 2026-12-19 文档整理时最近一次成功读回，本灯为 **开灯 / 亮度原始值 `200` / `5700 K`**；后续状态以实际 `query` 为准。
