# 第三盏：192.168.31.110（型号 `0x29010001`）

这盏灯最初是在 `.208` 暂时离线时、于本网段单播发现到的候选设备。后来用户要求对局域网内其他欧普灯全部尝试本地控制，确认这盏灯也属于授权验证范围，并已纳入 [欧普灯清单](../../LIGHTS.md)。

- 地址：`192.168.31.110`
- MAC：`88:a6:8d:0b:81:38`
- 型号：`0x29010001`（`Digt_8138`）
- 设备号：`4755644`（`0x004890bc`）
- 早期测试时的状态：开灯 / 亮度原始值 `255` / `5700 K`

当时的操作包括只读查询、亮度 `255 → 254 → 255` 并在每步后查询读回、幂等 `power=1` 与 `cct=5700` 写入（均得到 `ack_code: 0`）。随后在 2026-12-19 的全量验证中，又对亮度做了 `255 → 254 → 255` 的独立读回验证；详见 [all-lights-20261219](../all-lights-20261219/)。

全量验证结束后，用户又要求关闭本灯。关灯命令返回 `ack_code: 0`，随后查询确认 `power_on: 0`，亮度/色温保持 `255`/`5700 K`；该操作使本灯的“开关实际切换”得到验证。文档整理时再次查询成功，确认本灯仍为关灯状态（[最终状态查询](../all-lights-20261219/final-state-110.json)）；最新状态见 [欧普灯清单](../../LIGHTS.md)。

本灯当前地址为 `192.168.31.110`，不要与第二盏 `.208`（MAC `90:7a:be:00:e9:bc`，型号 `0x29010002`）混用身份。

本目录文件：

- [discovery.json](discovery.json)：发现应答
- [state-before.json](state-before.json)：临时测试前状态
- [brightness-254.json](brightness-254.json) / [state-254.json](state-254.json)
- [brightness-255.json](brightness-255.json)
- [power-on-ack.json](power-on-ack.json) / [cct-5700-ack.json](cct-5700-ack.json)
- [state-final.json](state-final.json)：恢复后的状态
