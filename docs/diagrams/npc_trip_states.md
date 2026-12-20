# NPC 行程狀態圖（07B-1）

`npc_trip.py` 的 `TripPhase` 與 `TRANSITIONS`。狀態只能經 `NPCTrip.enter()` 改變，不在表上的轉移會丟 `InvalidTransition`。每個狀態每幀做的事在 `restroom_traffic.py` 的 `RestroomTraffic._steps`（`_step_<狀態>`）。

```mermaid
stateDiagram-v2
    [*] --> TO_RESTROOM: 從教室出發（_set_off）

    TO_RESTROOM --> TO_STALL: 進廁所（V5：走到觀察點），有看起來空的／可能空的隔間
    TO_RESTROOM --> QUEUED: 都被佔用，排最短的隊
    TO_RESTROOM --> TO_EXIT: 每條隊都滿，放棄
    TO_RESTROOM --> USING: 開局時已在隔間內（populate_initial）

    QUEUED --> TO_STALL: 輪到自己且隔間空出
    QUEUED --> QUEUED: V5（R1d-3c-2e.3）：還在路上，位置被玩家先站進去，重選後改排別隊
    QUEUED --> TO_STALL: V5：同上，重選後有看起來空的隔間
    QUEUED --> TO_EXIT: V5：同上，重選後每條隊都滿

    TO_STALL --> OPENING_DOOR: 推門成功，門開始打開
    TO_STALL --> TO_STALL: 改變主意或推門發現有人，重選
    TO_STALL --> QUEUED: 重選後改排隊
    TO_STALL --> TO_EXIT: 重選後每條隊都滿

    OPENING_DOOR --> ENTERING: 門全開
    OPENING_DOOR --> TO_EXIT: G4-5b 清場（玩家躲在異性廁所的隔間，鐘響前 20 秒）
    ENTERING --> USING: 走到隔間內
    ENTERING --> OPENING_TO_LEAVE: B3-1 馬桶阻塞，出去另選
    USING --> OPENING_TO_LEAVE: 使用完畢，開鎖開門
    OPENING_TO_LEAVE --> STEPPING_OUT: 門全開
    STEPPING_OUT --> TO_EXIT: 走出門口，離開隔間
    STEPPING_OUT --> TO_STALL: B3-1 從阻塞的隔間出來，另選一間
    STEPPING_OUT --> QUEUED: B3-1 從阻塞的隔間出來，去排隊
    TO_EXIT --> TO_CLASSROOM: 走出廁所到走廊
    TO_CLASSROOM --> [*]: 回到教室（行程結束）
```

## 狀態說明

| 狀態 | 意義 | 移動 |
|---|---|---|
| `TO_RESTROOM` | 在教室（location 為 None，等門口沒人）或沿走廊走到廁所門 | 可繞路 |
| `QUEUED` | 走向隊伍或在隊伍中 | 走向隊伍可繞路；在隊伍中只往前補位，不繞、不穿過 |
| `TO_STALL` | 沿走道走到選定隔間門口；橫越下行走道前先讓下行的人 | 可繞路 |
| `OPENING_DOOR` | 在門口等門打開 | 不動 |
| `ENTERING` | 走進隔間 | 不繞路（門口沒空間） |
| `USING` | 在隔間內，依行為（一般、抽菸、吃東西）計時；門關上後可能上鎖 | 不動 |
| `OPENING_TO_LEAVE` | 開鎖、等門打開（擋住門不讓它關） | 不動 |
| `STEPPING_OUT` | 走出門口（擋住門不讓它關） | 不繞路 |
| `TO_EXIT` | 沿走道走到廁所出口 | 可繞路 |
| `TO_CLASSROOM` | 沿走廊走回教室（走較近的門；被擋在門口時直接進去） | 可繞路 |

G4-5b 清場（`RestroomTraffic.clear_out()`）：在 `TO_RESTROOM`（已進廁所）、`QUEUED`、`TO_STALL`、`OPENING_DOOR` 的人直接轉 `TO_EXIT`（沿用上表既有的轉移，只有 `OPENING_DOOR --> TO_EXIT` 是新的）；在隔間裡的（`ENTERING` 到 `STEPPING_OUT`）照常。之後這節下課才走到門口的人一進門就轉 `TO_EXIT`（`_arrive`），之後要重選隔間的人也一律 `TO_EXIT`（`_head_for_a_stall`）。

移動本身（前瞻繞行、讓路、穿過保險、被玩家擋住的判斷）由 `npc_walker.py` 的 `NPCWalker` 負責，與狀態無關。

大地圖（`floor_journey.py`，M4-1；RF-3c 前是 `floor_traffic.py`）用同一張狀態圖：一層樓是同一張地圖，「進廁所」「走出廁所」只換 NPC 所屬的位置，座標不跳。M4-2 起「從教室出發」是在某班的座位旁站起來，「回到教室」是走回自己的座位；兩者都只在玩家看不到時發生，看得到時就坐著等或站在座位旁等，狀態不變。
