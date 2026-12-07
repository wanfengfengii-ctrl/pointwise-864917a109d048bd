# 双路候选口播

普通节目的 JSON HTTP 接口见 `README.md`。节目可以在首次 `/release` 时登记一组候选口播。登记后，导播仍沿用 `/load`、`/advance` 和 `/playback`，每个出口按本路下一候播拍推进。

## 送稿与审听

`POST /release` 增加可选字段 `alternates`。例如 `{"source_ids":["A","B"],"common_id":"C"}`。`source_ids` 按播出优先顺序列两个不同的口播声部，拍域须完全相同。`common_id` 表示获独立授权的共同录音，在两稿当拍样值相等时使用该样值。共同号须与全部 `sources` 中的声部号不同。节目的其余声部须是底声。沿用原定稿成功响应。同节目号重送时，声部、候选顺序及共同号均须与原定稿相同。

带组节目沿 `/preview` 提交 `program_id` 和 `beat`，`exclude` 可省略或传 `null`。响应包含 `program_id`、`beat`、`policy`、`selection` 和 `candidates`。`policy` 为全台统一、公开的办理口径，值是 `on_air` 或 `editor`。待选时 `selection` 为 `null`，`candidates` 按优先顺序列出两稿各自与底声相加的结果。选定后只列专稿。每项包含 `source_id`、`mix` 和原格式 `contributions`。组外拍的候播结果只有适用的底声。预听只读。

## 选稿、撤声与实播

`POST /select` 接受 `program_id`、`request_id`、`source_id`，可在带组节目仍待选时指定候选，成功返回固定的 `selection` 对象。举例 `{"source_id":"B","basis":{"type":"editor","request_id":"E"}}`。同一 `/select` 办理号绑定原节目和原候选，成功后同参复领。

待选时，沿原 `/withdraw` 撤去一稿，撤声成功与选定另一稿同时生效。此时 `selection.basis` 为 `{"type":"withdrawal","request_id":"R"}`，`R` 是成功的原撤声号。原 `/withdraw` 和 `/query` 的已办回执仍可按原号读取。定稿后撤选中稿返 409，哪怕专稿尚未首次实播。另一稿的普通撤声回执沿用原接口，选稿结果保持原样。

待选的组内同值拍以共同号实际出声。贡献仍使用原格式，口播项的 `source_id` 是 `common_id`，`kind` 为 `spoken`。零样值也记录实际出处。待选的组内异值拍采用 `on_air` 口径时，随已成立的首次实播选定优先稿，依据为 `{"type":"on_air","output":"main","beat":2}`，其中出口和拍号取本次实播的实际值。该次未实际播出时不会因此结束待选。采用 `editor` 口径时，异值拍在仍待选时返回 HTTP 202，响应含 `status: pending` 和原 `next_beat`，查该拍仍返回 404。原拍在选稿后可继续办理。任一方式选定后，两路尚未实播的组内拍均交付同一专稿，包括后到出口的同值拍。实播失答后沿 `/playback` 查原拍，继续本路下一拍。

`/advance` 和 `/playback` 沿用原实录形状，列出真实贡献。`/issue` 对带组节目保存当时的 `selection` 和当时的两路实录。未选稿时也可签交班，此时 `selection` 为 `null`。`/read` 及同号签发返回原件。已播共同录音和已签交班的出处在后来选稿后仍保持原样。

字段格式无效返回 400。未知节目、声部引用或实播记录返回 404。改参、换稿、撤选中稿或办理对象已知但不具资格返回 409。普通节目沿用自己的原输入、回执及历史形状。

## 值班样例

用第 1、2 拍的底声 D=[5,5]、候选 A=[2,3]、B=[2,4] 和共同号 C。两路装妥后只播主流第 1 拍，值为 7，出处为 D、C。此时签一份交班，厅流实录为空且仍待选。撤 A 成功后选定 B。厅流首次播第 1 拍也是 7，出处为 D、B，两路第 2 拍均为 9。新交班列撤声依据，原交班仍反映主流共同首播和未选稿。

另一场沿用同样输入，主流第 1 拍出声后直接请求第 2 拍。`on_air` 口径实播 8 并确定 A，此后撤 A 返 409，即使实播回复丢失。`editor` 口径先返 202，此时撤 A 仍可成功，随后重投第 2 拍实播 9。

`python3 -B check_alternates.py --baseline` 执行普通节目对照。`python3 -B check_alternates.py` 在功能实现后走上述接口，核对实录、选稿和交班，并重开原库读回。运行清单的 `verify` 与 `demo` 可分别复跑原回归和普通值班样例。`start` 使用 `${POINTWISE_HOST}` 和 `${POINTWISE_PORT}` 启动环回服务，`GET /health` 返回就绪状态。
