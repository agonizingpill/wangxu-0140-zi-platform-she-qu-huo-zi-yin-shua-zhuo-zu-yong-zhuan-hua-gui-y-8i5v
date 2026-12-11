# 字台 · 社区活字印刷桌租用转化归因

虚构的夏镇活字工坊开两个租用桌，允许社区学员提前租桌印一张走马灯票。管理员把曝光、落座确认和设备维护写在三张登记表。过去常把最新预约计入旧推广，空闲被维护封锁后仍给用户推桌。字台处理三段事件和推广台位，返回有口径和许可范围的投放建议。

查询围绕社区印刷桌的档位广告和实际租用事件，交付附点击和确认预约双阶段估计的可投放印刷桌建议。重复租用不归给多个触点、曝光早于租用且必须过观察窗，维护停台优先使预测停止投放。

## 启动和复盘

需要 Python 3.11.2。以下命令在仓库根目录运行。

```sh
python3 -m app seed
python3 -m app demo
python3 -m app call mature-offer-views --role viewer --body '{"offer":"CARD-R","at":810,"wait":60}'
python3 -m unittest
docker compose up -d --build --wait
curl http://127.0.0.1:19819/health
```

服务 HTTP 的 `POST /session` 接受 `role` 和 `password` 并发放短期令牌。以 `Authorization: Bearer` 提交到 `POST /commands/<命令>`。`GET /commands` 列出当前权限范围。演示账号为 `admin`、`operator`、`viewer`，默认密码分别为 `admin-demo`、`operator-demo`、`viewer-demo`。

## 业务命令

| 模块 | 命令 | 用途 |
|---|---|---|
| 活字桌开放档期 | `table-operating-window` | 在维护和桌档有效窗口内返回可提供的印刷席位。 |
| 预约窗导流卡 | `desk-offer-capacity` | 按既有确认和桌档检查导流卡还能接收多少预约。 |
| 曝光点击事件 | `mature-offer-views` | 只统计已成熟且有授权的曝光，并剔除倒序的脏点击。 |
| 租用盖戳 | `attribute-desk-rentals` | 对每张真实确认租票使用最近的合格同桌点击；跨桌卡片不抢走归因。 |
| 双阶段估计发布口径 | `rank-desk-offers` | 只有可接新租用的卡进入 CTR/CVR 推荐，观察量不足则保留基线。 |
| 备纸走法登记 | `register-paper-plan` | 按该桌卡已授权看卡记录在各触点的实际成数，估出一份走法的用纸量。 |
| 备纸走法查阅 | `browse-paper-plan` | 按桌卡和日期列出已登记的走法及触点估计。 |
| 裁纸单 | `create-paper-cutting-order` | 在纸行允许的整刀张数里，挑出能让两种走法都不缺纸的最小一刀。 |
| 领队准信登记 | `finalize-paper-cutting-order` | 准信晚到时在原单补登最终走法，下刀张数保持不变。 |
| 裁纸单查询 | `get-paper-cutting-order` | 按日期和桌卡查订纸张数，以及两种走法各缺几张或剩几张。 |

### 备纸裁纸口径

推荐里固定的五成只作对照（`baseline_half_rate_sheets`），实际备纸按两处各自的成数：从该桌卡已授权、未撤销的看卡记录里，按触点分别汇总看卡数与点卡数。例如街口 40 看 10 点（0.25）、店里 40 看 30 点（0.75）时，街口 32/店里 8 的走法用 `32×0.25 + 8×0.75 = 14` 张，反向走法用 26 张。纸行当天只送一刀且只接整刀，`create-paper-cutting-order` 会拒绝让任一走法缺纸的刀（如 16 张会使 26 张的走法缺 10 张），并在可行刀里选最小的一张（28 张）。`get-paper-cutting-order` 的 `batch_evaluation` 给出每刀下两种走法的 `shortage`/`surplus`；领队准信登记后，`final_outcome` 给出最终走法的缺余。开单与准信登记支持 `Idempotency-Key` 重试，重试不重复订纸、不改已下刀张数；同一桌卡同一天只允许一张裁纸单，并发提交由写锁下的唯一约束串行化。

在线算法采用有效点击成熟窗、跨触点租用归因与贝叶斯计数平滑。有效记录、修订证据和操作回执经 SQLite WAL 持久化；命令执行和审计提交在同一事务。接口可用相应 `get-*`、`browse-*` 和 `revisions-*` 命令复核旧值与修订来源。

`fixtures/day.json` 包含虚构业务样例、操作和预期响应。第二次运行 `seed` 保留在线修订。`demo` 使用独立临时数据库并逐步输出 JSON。

容器包含 API、HTTP 网关、后台检查、SQLite 一致性备份与审计处理。默认数据库为 `data/service.sqlite3`。本地操作与容器的配置方法见 [运行手册](docs/operating.md)。项目采用 [MIT License](LICENSE)。
