# 社区电台双路延时播出服务

编辑用具名底声和口播定稿。审听员按拍预听并查看各声部的贡献。导播让主流与厅流独立推进。交班员签存各路实际播了什么，以及当时的撤声结论。

## 运行

需要 Python 3.11 标准库。所有命令从项目根目录运行。

```sh
python3 -B check_project.py
python3 -B -m output.service demo
python3 -B -m output.service serve --db radio.sqlite3 --port 8765
```

控制台提供 `check_project.py` 作为完整回归入口。单独运行导出的原 unittest 也可以使用 `python3 -B -m unittest discover`。demo 使用临时 SQLite 库和真实环回 HTTP，依次执行 `examples/shift.json` 中的公开请求并对照预期。正常启动只创建缺失结构。同一个数据库文件可以重开，已定稿节目、出口状态、撤声单和交班记录继续保留。样例需显式提交。

## JSON HTTP 接口

服务监听 `127.0.0.1`，各操作使用 `POST /操作名` 与 UTF-8 JSON 对象。正常业务结果返回 HTTP 200。输入不合法返回 400，超大请求返回 413，找不到节目或指定记录返回 404，状态冲突返回 409。错误对象含 `error` 和 `message`。业务撤声的 `pending` 和 `rejected` 都是撤声单状态。

| 操作 | JSON 字段 | 返回或影响 |
| --- | --- | --- |
| `release` | `program_id`, `sources` | 定稿并返回 `frozen`。同号同内容复用，同号改稿返回 `program_conflict`。 |
| `preview` | `program_id`, `beat`, 可选 `exclude` | 本拍 `mix` 与按申报顺序排列的 `contributions`。`exclude` 指定一个口播，也可省略或设为 `null`。 |
| `load` | `output`, `program_id` | 出口为 `main` 或 `hall`。装载空闲出口并返回 `next_beat`。已完成的同节目历史保留。 |
| `advance` | `output`, `program_id`, `beat` | 按预期下一拍提交 `played`，返回实际声部、混音与新游标。受办理中撤声影响时返回 `pending` 与原游标。 |
| `playback` | `output`, `program_id`, 可选 `beat` | 省略拍号时返回该节目在该出口的 `loaded`、`next_beat` 与有序 `entries`。指定拍号时返回一条实际记录。 |
| `withdraw` | `program_id`, `request_id`, `target` | 使用原号发起或续办撤声，按该原号返回 `pending`、`success` 或 `rejected`。 |
| `query` | `program_id`, `request_id` | 只读撤声单及原回执。待查时 `receipt` 为 `null`。 |
| `issue` | `program_id`, `request_id` | 原子签存该节目的两路核播记录，返回固定单据及 `handover_id`。同节目同请求号复领。 |
| `read` | `handover_id` | 返回原交班单。 |

每个声部包含 `source_id`、`kind`、`start`、`end`、`samples`。`kind` 可取 `bed` 或 `spoken`。区间是左闭右开的整数拍区间，样值数必须等于区间长度，布尔值和小数不计作整数。一个节目内身份唯一，拍域从所有声部的最早起点到最晚终点。每个贡献包含 `source_id`、`kind` 与该拍的 `sample`。有效零值仍有出处，内部空拍的 `mix` 为 0 且出处为空。混音为实际参与贡献的精确整数和。

## 值班样例

1. 编辑提交样例节目 `P`。底声 `B` 在第 1 至 3 拍的值为 2、5、5，口播 `T` 在第 2 拍为 3，口播 `U` 在第 3 拍为 2，尾声 `C` 在第 5 拍为 -2。
2. 审听员预听第 2 拍得到 8，排除 `T` 后得到 5。第 3 至第 5 拍原混音为 7、0、-2。
3. 导播将 `P` 装载到两个出口，各自推进第 1 拍，实播值均为 2。
4. 主流可以先到第 2 拍。提交会同时写实际声部、混音和下一拍。回包丢失后可用 `playback` 查实，游标已经推进的旧拍调用返回冲突。
5. 审听员用 `R` 申请撤掉 `T`。任一路实际播出过 `T` 就拒绝整单，否则成功裁决约束两路后续实播。待查期间关联拍保持候播，其他可播拍仍可推进。每节目可有一张待查单。
6. 两路各自续播。第 2 拍若已在任一路以 `B` 加 `T` 播出，另一出口仍播 8。若在实际播出前已成功撤声，两路第 2 拍都只播 5。重复提交原号须匹配节目与目标，查单不推进出口。
7. 交班员发起 `H`。单据分别保存两路 `through_beat`、下一候播拍、逐拍实录和当时可见的撤声单。空前缀没有实录，末拍已播时下一拍为 `null`。签存失败可按原请求重试。
8. 下一班在节目继续后按 `handover_id` 读回原观察。交班号为 `h-` 加节目号与原请求号组成的紧凑 JSON 字符串数组的 SHA-256 十六进制摘要，非 ASCII 字符按 JSON ASCII 转义。

例如样例定稿后可以单独预听。

```sh
curl -sS http://127.0.0.1:8765/preview -H 'Content-Type: application/json' -d '{"program_id":"P","beat":2,"exclude":"T"}'
```
