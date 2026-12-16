# 企劃書與實作的差異

由 `NOTES.md` 搬出（RF-1，2026-12-16）。`PROJECT_PROPOSAL.md` 是企劃階段的草案，以下為目前實作的對應方式。做選廁所策略、觀察記憶、跨樓層尋路等企劃項目時讀本檔，改完要更新。

| 企劃 | 目前實作 |
|---|---|
| A* 尋路（`AStarPathfinder`） | 只在 V5 廁所（含大地圖的六間；`walk_grid.py`、`routing_walker.py`，被擋時才找另一條路）。其他地方 NPC 沿 `map_data.py` 的固定走道、車道與航點移動，加上前瞻繞行與讓路 |
| 選廁所策略（Strategy Pattern） | 未實作 Strategy。NPC 先去自己樓層的同性廁所；大地圖到觀察點時每條隊伍都有 2 人以上，依個性有機率（一般 50%、不良 70%、孤僻 30%，每人最多一次）改去上一層或下一層的同性廁所（M5-1，`floor_journey.py`）。RF-3c 起廁所外的走法是策略物件（`Outside`：單獨一間的 `EntranceOnly`、大地圖的 `FloorJourney`），但選廁所本身仍是固定規則。出發時就選別層、依個性的策略、記憶留到 M5-2。NPC 以固定規則選隔間：開著且空的直接進、門關著就推門試、都不行排最短隊伍、全滿回教室 |
| `ObservationSystem`／`RestroomMemory` | 未實作。改為「只依看得到的資訊判斷」（門開著、有人排隊、推門結果），沒有跨時間的記憶 |
| `NPCBehavior` FSM | 行程狀態機在 `npc_trip.py`（`TripPhase`、`TRANSITIONS`、`NPCTrip`），各狀態的動作在 `restroom_traffic.py`；`behavior.py` 改為隔間內的行為（一般、抽菸、吃東西） |
| `QueueManager`（廁所一條隊） | 改為每間隔間一個 `StallQueue`（FIFO，NPC 可插隊） |
| `EventManager`／`GameEvent` | 未實作；只有 `Availability` 狀態 |
| `Building`／`Floor`、多樓層 | 舊版以 `map_data` 的樓層函式與位置 ID 表示；大地圖是 `floor_plan.FloorPlan`（每層一份）。大地圖的 NPC 走樓梯換層（M5-1，固定動線 `floor_stairs.py`，不用 A* 節點圖） |
| E 鍵互動 | 改為走過去推門；隔間內 E／F／L 為暫時版本 |
| 2D 俯視角像素風 | 大地圖與 V5 改為 Panda3D 第一人稱；舊版仍是俯視 |

已採納的方向（2026-12-09）：

- 樓層內維持固定走道加前瞻繞行（可預測、可重現、易測試）；A* 只在多樓層時用於樓層—樓梯—廁所的節點圖。2026-12-11 更新：V5 廁所內被擋時也用 A*（R1d-3c，使用者決定），動線圖仍是優先路線。
- 維持每間隔間一條隊伍：這是「排隊是賭注」的玩法來源，也是 NPC 非全知判斷的依據；換隊決策留到選廁所策略時做。
- 選廁所策略與觀察記憶只有在多間廁所時才有意義，等多樓層後再做。
