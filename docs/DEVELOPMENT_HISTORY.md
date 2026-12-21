# 開發歷程

《等廁所模擬器》從俯視 2D、假 3D 到 Panda3D 的過程，供期末簡報使用。
日期與數據出自 Git 紀錄、`docs/CHANGELOG.md`（各版本改了什麼）、`docs/FPV_R0_EVALUATION.md`、`docs/T1_RESULTS.md`。

## 一頁摘要

| 時期 | 日期 | 畫面技術 | 解決了什麼 | 留下什麼問題 |
|---|---|---|---|---|
| 俯視模擬 | 2026-11-21～12-10 | Pygame 2D | NPC 會走路、排隊、推門、使用隔間 | 俯視看得到一切，少了「不知道裡面有沒有人」的感覺 |
| 假 3D | 2026-12-10～12-12 | Pygame，CPU 投影 | 第一人稱、三層樓、可走的樓梯 | 樓梯達不到 60 fps；遮擋要寫很多特例；畫不出 NPC |
| Panda3D | 2026-12-12 起 | Panda3D，GPU | 效能、遮擋、人物、燈光與陰影 | 人多時的效能；大地圖的 NPC 還沒走進走廊與教室 |

三個時期用的是**同一套模擬程式**：NPC、排隊、便意的規則沒有因為換畫面而重寫。

## 三個可重新執行的里程碑

| Tag | Commit | 日期 |
|---|---|---|
| `milestone-topdown` | `81f597e439592b717b0217d8368593ddb70a4b37` | 2026-12-10 |
| `milestone-pseudo3d` | `cd644beb81e383852598508b8a81bb78392af9f8` | 2026-12-12 |
| `milestone-panda3d` | `603019c98d650d12c75a4a062d36d041a12bbe3a` | 2026-12-12 |

2026-12-12 實測：各自複製到全新資料夾、重新建環境並安裝套件後，三個都能啟動。

| Tag | WSL 啟動 | Windows 啟動 | 該版本的測試（WSL 全新環境） |
|---|---|---|---|
| `milestone-topdown` | 可以 | 可以 | 607 passed、1 xfailed |
| `milestone-pseudo3d` | 可以 | 可以 | 1114 passed、1 xfailed |
| `milestone-panda3d` | 可以 | 可以（提交前實測與試玩） | 沒有在全新環境重跑；提交前 1114 passed、1 xfailed，3D 部分 61 個 |

### 重新執行

用獨立資料夾，不會動到正在開發的版本。需要 Python 3.12（實測 WSL 3.12.3、Windows 3.12.10）。

```bash
git clone --branch milestone-pseudo3d https://github.com/lowayne2048/AOOP_Final_Project.git pseudo3d
cd pseudo3d
python3 -m venv .venv
.venv/bin/pip install pygame==2.6.1 pytest==9.2.0 pytest-xdist==3.8.0
.venv/bin/python main.py --map
```

Windows 把 `.venv/bin/` 換成 `.venv\Scripts\`，`python3` 換成 `python`。前兩個版本的 README 沒有指定套件版本，請用上面的版本安裝。

| Tag | 安裝 | 啟動 |
|---|---|---|
| `milestone-topdown` | `pip install pygame==2.6.1` | `python main.py`（正常遊玩），或 `python main.py --scenario between-aisles`（直接看排隊） |
| `milestone-pseudo3d` | `pip install pygame==2.6.1` | `python main.py --map`（大地圖），或 `--layout V5`（有 NPC 的廁所，按 7 切換俯視） |
| `milestone-panda3d` | `pip install -r requirements-3d.txt` | `python -m proto3d.game3d --mouse-look --map male`（大地圖），或不加 `--map male`（有 NPC 的廁所） |

### 展示時快速切回舊版（不用重新安裝）

現在的 `.venv` 就是三個里程碑需要的版本，所以在開發用的電腦上，直接在專案旁邊開一份舊版即可，不需要網路，也不會動到目前的程式：

```bash
cd ~/AOOP_Final_Project
git worktree add ../pseudo3d milestone-pseudo3d
cd ../pseudo3d
../AOOP_Final_Project/.venv/bin/python main.py --map           # 大地圖：教室、走廊、樓梯
../AOOP_Final_Project/.venv/bin/python main.py --layout V5     # 有 NPC 的廁所，按 7 切換俯視
```

看完後移除：

```bash
cd ~/AOOP_Final_Project
git worktree remove ../pseudo3d
```

| 里程碑 | 啟動（在該資料夾內，`python` 指上面的 `.venv`） | Python | Pygame | Panda3D |
|---|---|---|---|---|
| `milestone-topdown` | `python main.py`，或 `python main.py --scenario between-aisles` | 3.12.3 | 2.6.1 | 不需要 |
| `milestone-pseudo3d` | `python main.py --map`，或 `--layout V5` | 3.12.3 | 2.6.1 | 不需要 |
| `milestone-panda3d` | `python -m proto3d.game3d --mouse-look --map male` | 3.12.3 | 2.6.1 | 1.10.16 |

2026-12-12 移除舊第一人稱（A3a）前，用這個方式實測：表中的指令都能啟動並持續執行；`milestone-pseudo3d` 另外存下畫面，確認大地圖畫得出來。前兩個里程碑是在 WSL 以沒有視窗的模式測的，真正的視窗操作在前一節已經確認過。

舊第一人稱的操作：按住左鍵拖曳或方向鍵轉視角，WASD 移動，Shift 跑；數字鍵 7 切換俯視與第一人稱，8／9 調整視角寬度與水平線。

## 影片與截圖

都由該里程碑的程式實際執行產生，沒有後製加速（`tools/history_video.py`）。內容都包含男廁（2F）、樓梯、女廁（3F）。

| 影片 | 長度 | 說明 |
|---|---|---|
| [topdown.mp4](history/topdown.mp4) | 38 秒 | 這一版沒有教室內部，從教室門口的走廊開始；樓梯是過場。遊戲先跑 35 秒再開拍，讓廁所有人排隊 |
| [pseudo3d.mp4](history/pseudo3d.mp4) | 42 秒 | 教室與走廊各上下看一次，跑步時側看沿路教室，經男廁、樓梯，最後推開 3F 女廁的隔間門 |
| [panda3d.mp4](history/panda3d.mp4) | 42 秒 | 與上一支**同一條路線** |
| [compare_pseudo3d_panda3d.mp4](history/compare_pseudo3d_panda3d.mp4) | 42 秒 | 上面兩支並排，左假 3D、右 Panda3D |

兩支 3D 影片裡沒有 NPC：當時 NPC 只在 V5 廁所裡，還沒有進大地圖。影片是逐幀輸出，流暢度不代表當時的實際幀率，幀率請看下面的量測。

| | 假 3D | Panda3D |
|---|---|---|
| 教室 | ![](history/pseudo3d_classroom.png) | ![](history/panda3d_classroom.png) |
| 樓梯 | ![](history/pseudo3d_stairs_up.png) | ![](history/panda3d_stairs_up.png) |
| 男廁 | ![](history/pseudo3d_restroom_2F_room.png) | ![](history/panda3d_restroom_2F_room.png) |
| 女廁 | ![](history/pseudo3d_restroom_3F_stalls.png) | ![](history/panda3d_restroom_3F_stalls.png) |
| 女廁隔間內 | ![](history/pseudo3d_restroom_3F_stall_open.png) | ![](history/panda3d_restroom_3F_stall_open.png) |

| 俯視：走廊 | 俯視：男廁 | 俯視：女廁 |
|---|---|---|
| ![](history/topdown_hallway_classroom_door.png) | ![](history/topdown_restroom_2F_men.png) | ![](history/topdown_restroom_3F_women.png) |

同一位置站 30 人的對照：[t1_compare_people.png](diagrams/t1_compare_people.png)。

## 各階段

### 1. 俯視模擬（2026-11-21～12-10）

- **12-07～12-08**：廁所與走廊場景、隔間與旋轉門、NPC 類別與行為、玩家使用隔間過關。
- **12-09**：NPC 從教室走到隔間再回去、每間獨立排隊、不知道隔間裡有沒有人而要推門試探、角色碰撞、三層樓。

| 遇到的問題 | 做法 | 結果 |
|---|---|---|
| NPC 移動、行程、排隊都在同一個檔案，難以修改 | 拆成移動、行程狀態機、廁所交通三個模組（07B-1） | 行為與亂數不變，之後能只換其中一部分 |
| NPC 繞路後斜切穿過隊伍 | 繞完先回到原路線；改用「離目標沒有更近」判斷卡住（07B-2） | 重疊幀數 244 → 1（6 種子 × 5 位置） |
| NPC 行為難以重現和檢查 | 固定亂數種子、固定情境、除錯工具（07T） | 每個情境都能自動測試 |
| 測試越來越慢 | 平行執行（07T-1） | 約 115 秒 → 30～45 秒 |

### 2. 假 3D（2026-12-10～12-12）

- **技術選擇**：評估後採用「線段投影加每欄深度緩衝」，用 Pygame 畫 320×180 再放大。當時沒有換引擎，因為廁所一間的畫面每幀只要約 1.3 ms。
- **12-11**：五個男廁布局原型，選定 V5；NPC 有人的身形，被擋時用 A* 找路；做出「站進圓圈才算排隊」的規則。
- **12-11～12-12**：整層大地圖、教室、三層可走的樓梯、頂樓。

| 遇到的問題 | 做法 | 結果 |
|---|---|---|
| 排隊位置寫死在座標常數，換布局就不能用 | 把隊伍與走道改成布局物件（R1d-2） | 同一套 NPC 程式能用在不同布局 |
| 入口被擋時 NPC 卡死或穿牆 | A* 尋路，並保證 NPC 不進牆（R1d-3c） | V5 的 NPC 不再穿牆 |
| 玩家稍微偏離隊伍就被移出 | 改用地上的圓圈判定（R1d-3c-2d、2e） | 規則看得見，玩家與 NPC 判斷一致 |
| 樓梯、平台、矮牆互相遮擋錯誤 | 逐項加排序、共平面與剔除的特例（M2a、M2b-1） | 畫面正確，但特例越來越多 |
| 樓梯路線太慢 | 剔除看不到的面（M2b-1） | 仍達不到目標，p95 約 20 ms |

### 3. Panda3D（2026-12-12 起）

- **方式**：先在獨立分支試驗（T1），量測後才決定（T2），再到 Windows 確認（A0）。
- **原則**：原有的 Python 模擬是唯一的遊戲狀態，Panda3D 只讀取狀態來畫。

| 遇到的問題 | 做法 | 結果 |
|---|---|---|
| 怎麼確定換畫面沒有改到遊戲規則 | 錄下同一組輸入，兩邊逐幀比對狀態 | 兩條路線共 3028 幀完全相同，Windows 與 WSL 也相同 |
| WSL 預設用軟體繪圖 | 設定改走 GPU（D3D12） | 使用內建顯示卡 |
| WSL 無法鎖定滑鼠 | 到 Windows 執行並實作滑鼠鎖定（A0） | 移動滑鼠就能轉頭 |
| 注音輸入法讓 WASD 失效 | 遊戲視窗停用輸入法（A0） | 開著注音也能走動（使用者確認） |

**量測結果（p95，ms，越低越好；60 fps 要在 16.7 以內）**

| 場景 | 假 3D 320×180，WSL | Panda3D 1280×720，WSL | Panda3D 1280×720，Windows |
|---|---|---|---|
| V5 廁所 | 10.5 | 6.4 | 2.0 |
| 樓梯 | 20.0 | 6.6 | 2.1 |

假 3D 沒有在 Windows 量過。兩種畫面的解析度不同，完整條件與限制見 `docs/T1_RESULTS.md`。

### 為什麼換引擎

1. 樓梯是大地圖的核心，假 3D 在這裡達不到 60 fps，解析度還只有 320×180。
2. 每加一種立體物件就要處理一次遮擋；3D 引擎的深度緩衝直接解決。
3. 下一步需要在第一人稱看到 NPC，假 3D 要從頭做，Panda3D 在試驗時已經完成。

### 4. 移除舊的第一人稱（2026-12-12，A3a）

Panda3D 版有了選單、遊戲資訊與開發工具後，`main` 上的 Pygame 第一人稱就移除了（約 700 行），避免兩套畫面長期並行。俯視版保留，NPC 與遊戲規則沒有改動：兩條重播路線的逐幀結果與移除前相同。之後要看舊畫面，用上面的里程碑還原。

模擬與畫面分開，是能在短時間內換掉畫面的關鍵。完整比較見 `docs/T2_ENGINE_REPORT.md`。

### 5. 大地圖、美術與學生（2026-12-12～12-13）

- **大地圖**：建築兩端開放、女兒牆與樓梯細節（M2b-2）。
- **美術（M1c）**：1F 的步道與花圃、教室、走廊、廁所的造型，再統一色調，加上描邊、天空與窗光。
- **學生（NPC-1、NPC-2）**：髮型、髮色、制服各有比例，隨機組合；走路與站立的動作。
- **廁所有人（M4-1）**：六間廁所都有 NPC 使用與排隊。

| 遇到的問題 | 做法 | 結果 |
|---|---|---|
| 一層樓是同一張地圖，NPC 進出廁所不能再靠換場景 | 走過門口時只換所屬位置，座標不跳；同一層的人互相擋路（M4-1） | 15 個種子各 200 秒，沒有跳位置、沒有人進牆 |
| 整層樓的 A* 格子太大 | 每間廁所各自一份小地圖 | 只搜尋那間廁所 |
| 每個學生要長得不同，又不能影響遊戲的亂數 | 長相用學生編號當獨立種子 | 同一個學生每次都一樣，遊戲結果不變 |

## 簡報口頭補充：可調參數與 OOP（2026-12-21）

demo 時口頭介紹，不放投影片。

- 沒有單一的參數檔，參數放在用它的類別旁邊，有三種寫法：
  - **設定類別（參數物件，frozen dataclass），建構時注入**：`FeltSettings`（假便意：絞痛、消退、上課後的變化）、`UrgencySettings`（真便意的速度與懲罰）、`TrafficSettings`（每層樓的出發間隔、學生類型比例；三層樓是同一個類別的三組值）、`TroubleSettings`（馬桶阻塞、故障機率）。例：`FeltUrgency(rng, settings)` 不讀全域數字，測試與除錯可以換一組設定而不改程式。
  - **類別屬性，子類別覆寫（多型）**：`NormalUseBehavior`／`LongUseBehavior` 的使用時間 `DURATION_RANGE_S`；各人格的 `CUT_IN_CHANCE`、`LOCK_CHANCE`（不良學生常插隊、獨行學生不插隊）。
  - **模組常數**：`BREAK_LENGTH_S`、`GOING_OUT`、`RESULTS_S` 等。這是最不 OOP 的部分：不能注入、不能整組替換。
- 為什麼不集中成一個 `balance.py`：所有模組都依賴同一個檔案，類別不再擁有自己的參數（「上帝設定檔」），耦合變高。
- 未來改進：各類別保留自己的設定類別，另建 `GameBalance` 把它們組合起來，開局由 `SceneManager` 一次注入；模組常數也收進各自的設定類別。單一調整入口，又不破壞封裝。
- 實例：G4-10、G4-11 的平衡調整（絞痛、消退、隊伍、人數）幾乎都只改設定類別或類別屬性的值，沒有動到邏輯。

## 維護規則

- 三個 `milestone-*` tag 不移動、不刪除。
- 舊的第一人稱已在 A3a 移除（移除前已重新還原 `milestone-pseudo3d` 並確認能啟動），只能從 tag 還原。
- 之後有重要階段時，在這份文件補上日期、選擇、問題與結果。
