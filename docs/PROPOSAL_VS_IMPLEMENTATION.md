# 企劃書與實作的差異

由 `NOTES.md` 搬出（RF-1，2026-12-16），2026-12-21 依 M5、B、G 系列更新。`PROJECT_PROPOSAL.md` 是企劃階段的草案，以下是目前實作的對應方式；給玩家與老師看的精簡版在 `README.md`「與企劃書的差異」。改到相關功能時更新本檔。

| 企劃 | 目前實作 |
|---|---|
| 2D 俯視角像素風 | Panda3D 第一人稱（T2 選型），三層樓、頂樓加校園。俯視版在 RF-2 退役（tag `before-rf2`） |
| `Game`、`ExplorationScene`、`SceneManager.render` | `SceneManager`（`scenes.py`）是遊戲狀態機（封面、選角色、載入、遊玩、暫停、上課、結算），不畫畫面；玩家的互動在 `PlayScene`／`FloorScene`（`floor_scene.py`）；畫面全在 `frontend3d/`，只讀遊戲狀態 |
| `Building`／`Floor`、多樓層 | 大地圖是 `floor_plan.FloorPlan`（每層一份），位置 ID 由 `map_data` 的函式產生；全校的廁所與 NPC 在 `School`（`school.py`）。NPC 走樓梯換層用固定動線（`floor_stairs.py`），不用 A* 節點圖 |
| `UrgencySystem`（`advance`、`is_failed`） | `UrgencySystem`（`urgency.py`）是真便意；另有 `FeltUrgency`（`felt_urgency.py`，以 `Distortion` 子類別合成），畫成大腸給玩家看（G4）。數值在 `UrgencySettings`、`FeltSettings` |
| E 鍵互動、`InteractionController` | 走過去推門；K 敲門、在隔間裡 F 開門、L 上鎖、E 坐上馬桶，再連按 E 或滑鼠左鍵用力（`defecation.py`）。隔間的每個動作回傳 `InteractionResult` |
| `Stall`（空閒、使用中、故障、清潔中） | `Stall`（`stall.py`）：`Availability` 只剩可用與故障；另有馬桶阻塞（`clogged`）。門是會旋轉的 `StallDoor`。清潔中在 B3 移除 |
| `QueueManager`（企劃本來就是每間隔間各自排隊、由玩家決定排哪一間；以前這裡寫成「廁所一條隊」是誤植） | 每間隔間一條 `StallQueue`（FIFO，NPC 可插隊），由 `StallLines` 管理；玩家站進白圈才算排隊 |
| `StallActivity` | `NPCBehavior`（`behavior.py`）：`NormalUseBehavior`、`LongUseBehavior`（長時間占用，B3 取代抽菸、吃東西） |
| `NPC`（持有策略、記憶、行為） | `NPC` → `MaleNPC`／`FemaleNPC` → 個性（一般、不良、孤僻，用 mixin 組合）。NPC 只持有自己的行為與屬性；行程、走法、選廁所在 `NPCTrip`、`NPCWalker`、`restroom_choice.py` |
| `NPCBehavior` FSM | 行程狀態機在 `npc_trip.py`（`TripPhase`、`TRANSITIONS`、`NPCTrip`），各狀態的動作在 `restroom_traffic.py`；狀態圖在 `docs/diagrams/npc_trip_states.md` |
| `ObservationSystem` | 沒有獨立的類別。NPC 只依看得到的資訊判斷：門開著、有人排隊、推門的結果（07D-2）；走到觀察點才看得到隔間 |
| `RestroomMemory` | `restroom_choice.RestroomMemory`（M5-2c-2）：每人記得看過的廁所最短隊伍與時間，過期作廢；沒有記憶時當作沒人排隊但隔間有人。不做班級記憶 |
| 選廁所策略（`RestroomSelectionStrategy`：`NearestStrategy`、`ExpectedWaitStrategy`、`ImpatientStrategy`） | `restroom_choice.py`（M5-2）。出發時 `RestroomPick`（`OwnFloor`、`Nearest`），由每人的動機值與閾值決定；看到很滿時 `WhenFull`（`CutIn`、`GoBackToClass`、`WaitInLine`、`TryAnotherFloor`），依序判斷插隊、便意不急就回教室、比較「在這裡等」與「走去別層再等」的時間、再用動機值決定是否冒險。策略不綁個性 |
| 換目標的冷卻時間 | 一節下課最多換 3 次廁所 |
| `ImpatientStrategy`（等太久改換目標） | 未實作。設計在 `docs/QUEUE_SWITCHING_07D3.md`（07D-3 換隊，暫停中） |
| `AStarPathfinder` | 只在廁所裡被擋時用 A*（`walk_grid.py`、`routing_walker.py`、`queue_space.py`；全校每幀最多 2 次，`SearchBudget`）。教室與走廊沿固定路網（`classroom_ways.py`）加前瞻繞行與讓路，被擋時改走另一條固定路線（`FloorWalker.other_route`）；校園用固定路線（`campus_plan.py`、`campus_walker.py`） |
| `EventManager`／`GameEvent`（故障、清潔、驅離） | `StallEvents`（`stall_events.py`，B3）：馬桶阻塞、故障，跨節延續；長時間占用是 NPC 的行為。驅離改成進異性廁所被看到就失敗（`caught.py`，B5） |
| UI：便意條、互動提示、隔間狀態 | 大腸（`frontend3d/colon3d.py`）、按鍵提示、訊息；隔間外不顯示有沒有人（設計如此）。另有成就、排行榜、成績單、音效 |
| C 模式（專屬互動畫面） | 未實作 |

已採納的方向（2026-12-09，保留當時的紀錄）：

- 樓層內維持固定走道加前瞻繞行（可預測、可重現、易測試）；A* 只在多樓層時用於樓層—樓梯—廁所的節點圖。2026-12-11 更新：V5 廁所內被擋時也用 A*（R1d-3c，使用者決定），動線圖仍是優先路線。之後跨樓層（M5-1）也改用固定動線，沒有做節點圖。
- 維持每間隔間一條隊伍：這是「排隊是賭注」的玩法來源，也是 NPC 非全知判斷的依據；換隊決策留到選廁所策略時做。
- 選廁所策略與觀察記憶只有在多間廁所時才有意義，等多樓層後再做（M5-2 已做）。
