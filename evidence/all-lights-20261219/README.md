# 2026-12-19 全量欧普灯控制验证证据

本目录记录对局域网内全部 4 盏欧普灯的发现和控制验证。总表见 [LIGHTS.md](../../LIGHTS.md)。

## 文件说明

- [discovery-scan.json](discovery-scan.json)：向 `192.168.31.1-254` 逐地址发送 Opple v2 发现请求后的 4 个应答者。
- `discovery-146.json`、`discovery-110.json`、`discovery-161.json`、`discovery-208.json`：四盏灯各自的发现应答原文。
- `baseline-146.json`、`baseline-110.json`、`baseline-161.json`、`baseline-208.json`：验证前的只读查询。
- [control-summary.json](control-summary.json)：四盏灯的测试亮度、ACK、测试后状态、恢复后状态和错误列表。
- `146-*`、`208-*`、`110-*`、`161-*`：逐灯的控制原始请求/应答，文件名前缀是 IP 的最后一段。
  - `*-write-test.json`：写入比基线小 1 的亮度。
  - `*-query-after-test.json`：查询并确认测试亮度。
  - `*-write-restore.json`：恢复基线亮度。
  - `*-query-final.json`：查询并确认恢复。
- `161-idempotent-power-on.json`、`161-idempotent-cct-5700.json`、`161-query-final-after-idempotent.json`：第四盏的幂等开关/色温 ACK 测试和最终查询。
- `final-state-146.json`、`final-state-208.json`、`final-state-110.json`、`final-state-161.json`：2026-12-19 文档整理时再次查询成功读回的四盏灯状态。

四盏灯均通过“亮度写入 → 查询确认变化 → 恢复 → 查询确认恢复”的测试；测试结束后都回到各自的基线状态。

文档整理时四盏灯的最终状态均已成功查询并保留在 `final-state-*.json` 中；最新状态汇总见 [LIGHTS.md](../../LIGHTS.md)。
