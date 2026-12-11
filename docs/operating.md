# Service operation

Run `python3 -m app demo` from the project directory for the deterministic example. It uses a disposable store. Use `python3 -m app --database ./data/local.sqlite3 seed` to install the sample records into a store that will survive process exits.

`python3 -m app commands --role operator` lists the available local commands. To submit one, pass its name and a JSON object to `python3 -m app call`. The command writes JSON to standard output. Input errors write a structured error to standard error and exit with status 2.

Compose exposes only the gateway on loopback. The application, worker, snapshot process and audit process use the same SQLite volume. For a persistent local setup, set a unique secret and passwords before first exposing the gateway to a shared host.

## 备纸裁纸单流程

`register-paper-plan` 按触点实际成数估纸，`create-paper-cutting-order` 在整刀张数里选不缺纸的最小一刀，两者都属 `operator`/`admin`；查单 `get-paper-cutting-order` 对 `viewer` 开放。下单与领队准信登记带 `--request-key` 重试时不重复订纸、不改下刀数。

```sh
python3 -m app --database ./data/local.sqlite3 call register-paper-plan --role operator \
  --body '{"code":"PP-A-STREET","offer":"CARD-R","day":"2026-12-12","plan":"route-a","surface":"street-corner","expected_views":32}'
python3 -m app --database ./data/local.sqlite3 call create-paper-cutting-order --role operator \
  --request-key cut-2026-12-12 \
  --body '{"code":"PCO-1","offer":"CARD-R","day":"2026-12-12","allowed_batches":[16,28]}'
python3 -m app --database ./data/local.sqlite3 call get-paper-cutting-order --role viewer \
  --body '{"offer":"CARD-R","day":"2026-12-12"}'
python3 -m app --database ./data/local.sqlite3 call finalize-paper-cutting-order --role operator \
  --request-key final-2026-12-12 --body '{"code":"PCO-1","plan":"route-b"}'
```

走法估计要求该触点已有已授权、未撤销的看卡记录（`offer_views.consented=1`），否则返回 `missing_evidence`；没有任何可行刀时返回 `no_feasible_batch` 且不落单；同一桌卡同一天重复下单返回 `single_order`。完整的 80 笔看卡、两份走法、并发与幂等场景见 `tests/test_paper_cutting.py`。
