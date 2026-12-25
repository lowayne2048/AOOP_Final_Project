# CLAUDE.md

AOOP 期末專題《等廁所模擬器》（Toilet Waiting Simulator）。Python 3.12、Pygame 2.6.1、Panda3D、pytest，開發環境 WSL。
Repository：lowayne2048/AOOP_Final_Project，分支 main。

新對話開始時先讀 `NOTES.md`（進度、待辦、已知問題）。其他文件需要時才讀：

- `docs/ARCHITECTURE.md`：每個模組的詳細說明與實作細節。要改某個模組時先讀該列；改完同步更新該列（新增模組時也加一列）。
- `docs/CHANGELOG.md`：已完成的版本改了什麼（依版本編號）。階段提交後把該版本寫進去，`NOTES.md` 只留未完成的事與仍有效的決定。
- `docs/DESIGN_DECISIONS.md`（使用者已定案的設計決策，改相關功能前讀）、`docs/QUEUE_SWITCHING_07D3.md`（07D-3 換隊設計）、`docs/PROPOSAL_VS_IMPLEMENTATION.md`（企劃書與實作的差異）、`docs/R1D_LAYOUTS.md`（V1～V5 布局）。
- `docs/AI_PROJECT_RULES.md` 是同一套規則的完整說明（含遊戲設計原則），與本檔保持一致。規則變更時兩者一起更新。

## 回覆方式

- 繁體中文，專業、直接、精簡，不用 emoji。
- 使用者熟悉遊戲構想，Git／WSL／程式細節需要時再具體說明。

## 工作流程（必須遵守）

1. 每個階段：先提出具體計畫 → 使用者確認 → 實作 → 跑必要的測試 → 回報。每個階段只跑必要的測試：改到的模組與直接相關的測試檔；行為不該改變的程式改動（重構等）加跑兩條 `replay`（遊戲迴圈版，兩條共約 5 秒；改到 `frontend3d` 的輸入或每幀流程時再加 `--panda --offscreen`）；行為改動的 digest 本來就會變，不必跑來比對，若改變則提交時更新「指令」記錄的 digest；沒有必要（例如只改文件）就不跑。完整 pytest 在一個大系列或大段落（例如 RF-3b、M1c、M5-2 全部）結束時跑一次（2026-12-17 使用者同意，取代原本每階段跑完整 pytest 的規定）；即使改動動到核心（例如 NPC 出發、行程），階段中也只跑相關的測試檔，不自行加跑完整 pytest，除非使用者要求（2026-12-17 使用者再次確認）。
2. 回報內容：改動檔案、測試結果、手動驗證步驟、`git status`、未解決問題。
3. 使用者手動測試，回覆沒問題後，由 Claude 選擇性 `git add`（只加該階段的檔案，不用 `git add .`）、commit、push origin main，不必再問。
4. 使用者確認前不 commit、不 push。先看 `git status`／`git log`，使用者可能已自行提交。
5. 禁止 `git reset --hard`、`git restore` 等會覆蓋修改的指令。
6. 不為了讓測試通過而刪測試。若規格改變導致測試要改，回報中逐一列出修改／移除的測試。
7. 只做當前階段；發現其他 bug 先回報，不順手修。
8. Commit 訊息用 conventional 格式（`feat:`、`fix:`、`refactor:`、`docs:`、`test:`），結尾加：
   `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`
9. 階段編號：如 `06C-2`，數字是 commit 邊界，`.1` 等小數是該階段的補丁。
10. 詢問下一階段時，依 `NOTES.md` 待辦的優先級（P1→P3）列出編號選項與簡述，由使用者決定。
11. 預計超過約 1 分鐘的量測或模擬，先告訴使用者規模與預估時間，同意後再跑。
12. 行為改動要附數據：用暫時的 `git worktree`（放在 scratchpad，用完移除）跑改動前版本，與新版以相同腳本、種子、玩家位置對照（重疊幀數、穿過次數、回到教室人數、卡超過 5 秒次數）；上一個階段已用同一腳本、種子、玩家位置跑過並存下的數據直接拿來當舊版比，不重跑舊版（2026-12-19 使用者：種子相同時重跑舊版只是浪費時間與算力；沒存就算了）。舊版的數據一律從記錄中拿（CHANGELOG、NOTES、scratchpad 存下的結果）；只有使用者明說「跑新舊對照」時才開 worktree 重跑舊版，沒有記錄就只附新版數據並註明（2026-12-21 使用者）。只模擬相關樓層、多核心平行可大幅縮短時間（只跑一層樓時亂數順序與完整遊戲不同，新舊版要用同一腳本比較）。V5 的改動不必再附 V0（舊廁所）逐幀新舊比對（2026-12-11 使用者同意），V0 的自動測試照常要通過。重構（RF 系列，只改結構、不改行為）免做新舊對照（2026-12-16 使用者同意），改以完整 pytest 通過、兩條 `replay` digest 不變、RNG 抽取順序不動作為行為沒變的證明。
13. 新測試要確認真的測到改動：用 monkeypatch 把新功能關掉時應該失敗。
14. `/compact`、`/clear` 由使用者自行執行。使用者表示要 compact 或 clear 時，先確認 `NOTES.md` 已記下下一階段所需的資訊、規則改動已寫進 `CLAUDE.md` 與 `docs/AI_PROJECT_RULES.md`（只有文件改動未提交時先提交；未經手動測試確認的程式改動仍不提交，並在回覆中說明），再告訴使用者可以執行。
15. 遇到耗時與效益不成比例的流程（測試、量測、重跑）、可能不對的方向（工具、引擎、架構），或佔用過多 token 的文件時，不要只照現有規則做下去：主動說明成本，提出替代方案與要寫進本檔的具體文字，由使用者決定（2026-12-25 使用者：AI 只照 CLAUDE.md 辦事、不主動提出流程改善；GPT 寫的第一版 `AI_PROJECT_RULES.md` 第 9 節原有此規則，遷移時遺失）。
16. 第一版效果不好，或問題常見、應該已經有人解過時，先上網查別人的做法，再提計畫（2026-12-25 使用者：AI 不會主動查，07B-2 被提醒後才參考 Reynolds 的 path following）。
17. 每個系列結束時，主動做一次專案風險評估：各部分進度是否失衡（例如功能做很多但沒手測、美術落後邏輯、文件過時）、剩餘時間下的優先級、哪些可以延後或砍掉，列成選項由使用者決定（2026-12-25 使用者）。
18. token 的大頭是對話長度，不是固定文件（`docs/AI_USAGE.md` 附錄 D：RF-1 瘦身只讓每次呼叫少約 6%）：一段對話做完一個系列，就提醒使用者壓縮或開新對話；大檔案只讀需要的段落（2026-12-25 使用者）。

## 指令

- 測試：`.venv/bin/python -m pytest -q -n auto --dist worksteal`（平行執行，約 4 分鐘（16 核心 WSL）。系統沒有 `python` 指令。只跑單一檔案或少數測試時不必加 `-n`）
- 環境：只有一個 `.venv`（`.venv/bin/pip install -r requirements.txt`，含 Panda3D）。上面的測試指令也包含 3D 版（`frontend3d/tests`）
- Windows 測試副本：`tools/sync_windows.sh` 把 WSL 的版本單向覆蓋到 `C:\AOOP3D\code`；程式只在 WSL 改，不在副本改。執行（PowerShell）：`cd C:\AOOP3D\code; ..\.venv\Scripts\python.exe main.py --map`
- 執行：`.venv/bin/python main.py`（開始畫面選男女，進大地圖；RF-2a 起只有 Panda3D 版，俯視版在 tag `before-rf2`）；`--mute` 不出聲；開發工具 `--debug`、`--seed N`、`--speed 1|2|4|8`、`--map [male|female]`（跳過開始畫面）、`--no-mouse-look`、`--mouse-speed X`。`--debug` 或 `--speed` 才有除錯工具（1 除錯顯示、2 暫停、3 逐幀、4／5 速度、6 凍結便意、7 陰影、8 逐像素光照、9 截圖；G4-9 起字母鍵切換測試情境，見除錯面板與 `debug_scenarios.py`）
- 3D 逐幀比對：`frontend3d/replay`，兩條路線 `restroom`（2F 男廁）、`stairs`；改動不該影響遊戲時 digest 要不變：`6115777d`、`6b9fb93d`（B8.1 起）。量每幀時間用 `game3d --report`

## 模組一覽

詳細說明在 `docs/ARCHITECTURE.md`。

| 檔案 | 用途 |
|---|---|
| `main.py`、`debug_tools.py`、`debug_scenarios.py` | 進入點（一律開 Panda3D 版）；除錯工具的時鐘 `DebugClock`；除錯的測試情境（G4-9：字母鍵，絞痛、真便意、傳送到隔間／異性廁所／隊尾／頂樓／跑道等） |
| `frontend3d/` | Panda3D 第一人稱（只有大地圖）。只讀遊戲狀態，不寫回；遊戲程式只有 `main.py` 匯入它。造型：`classroom3d`、`hallway3d`、`restroom3d`、`garden3d`、`surroundings3d`；校園（M1c-6，只看得到）：`campus3d`、`campus_buildings3d`、`sports3d`、`campus_green3d`；人物：`looks3d`、`figure3d`、`motion3d`、`people3d`、`desks3d`、`sight3d`；介面：`menu3d`（G3 起每個畫面畫成實物）、`hud3d`、`colon3d`（G4-1 便意的大腸）、`debug3d`、`intro3d`（G2 載入與上課過場、拉進教室）、`screen2d`、`pictogram`（G3 廁所小人等圖示）、`failing3d`（G3 失敗時的鏡頭）；聲音：`sound3d`（G5，素材由 `tools/make_sounds.py` 截成 `assets/sounds/game`）；顏色：`colors3d` |
| `scenes.py`、`floor_scene.py`、`school.py`、`bumps.py` | `SceneManager`、`StartScene`、`GameState`；`PlayScene`、`FloorScene`（大地圖）；全校的廁所與 NPC（`School`）；撞人冷卻（`Bumps`） |
| `map_data.py`、`floor_plan.py`、`layout_prototypes.py`、`campus_plan.py` | 舊版地圖座標與樓層 ID；大地圖每層的 `MapData`；廁所布局 V5（V1～V4 已在 RF-2a 移除）；校園配置（M1c-6，俯視圖 `tools/campus_map.py`） |
| `game_map.py`、`campus_ground.py`、`render_geometry.py`、`fp_camera.py` | 碰撞（M1c-7b：玩家可走出本棟到校園，撞牆加便意）、校園的碰撞、牆段與射線、第一人稱鏡頭 |
| `restroom_layout.py` | NPC 在廁所走與排的幾何（`QueueLine`、`Lane`、`TailJoinLayout`） |
| `player.py`、`body_shape.py`、`collision.py`、`no_cutting.py` | 玩家移動；身體方向；每幀的碰撞快照 `Bodies`；玩家不能插隊（P2-5：門口隱形牆、站在隊首前被推開） |
| `npc.py`、`gender.py`、`behavior.py`、`classmates.py`、`class_roster.py` | NPC 類別階層、隔間內行為、坐著的同學、每班名冊與學生編號（`2-1-66`） |
| `npc_walker.py`、`routing_walker.py`、`floor_walker.py`、`walk_grid.py`、`queue_space.py` | NPC 移動、A* 繞路 |
| `npc_trip.py` | 行程狀態機（`TripPhase`、`TRANSITIONS`） |
| `felt_urgency.py` | 假便意（G4-6：大腸顯示的便意；絞痛、撞到暴衝、上課變化、不等速；`Distortion` 子類別與 `Bounds`；超過 100 三秒失敗；G4-7：絞痛前的預兆、假警報、獎勵也減假便意） |
| `defecation.py` | 拉肚子（G4-5a：坐上馬桶後連按 E 或滑鼠左鍵，次數與真便意成正比；G4-5b：在異性廁所拉完要走出去才過關，鐘響前 20 秒清場） |
| `restroom_traffic.py`、`floor_journey.py`、`floor_stairs.py`、`restroom_choice.py` | 廁所交通：一間廁所（V5）、大地圖上廁所外的走法（`FloorJourney`）、換層、選哪一間廁所（動機值與閾值） |
| `restroom_routes.py`、`stall_lines.py`、`line_walking.py`、`arrivals.py`、`restroom_outside.py` | 廁所交通的組件（RF-3b、RF-3c）：廁所外的走法策略（`Outside`、單獨一間的 `EntranceOnly`）；廁所裡的路線（`RestroomRoutes`）；各隔間的隊伍與玩家在隊伍裡（`StallLines`）；隊伍裡的 NPC 怎麼走（`LineWalking`）；新 NPC 與出發時間（`Arrivals`） |
| `outings.py`、`campus_walker.py`、`campus_sight.py` | 下課走出本棟的學生（M5-3：去處、先後上廁所、結伴、其他大樓的學生）；校園上的人怎麼走（會撞、不避讓）；模擬這邊玩家看不看得到校園（M5-4a：看不到就不互撞、其他大樓的學生不在場） |
| `classroom_ways.py`、`player_sight.py`、`traffic_settings.py` | 教室與走廊路網、玩家視線、各樓層 NPC 設定 |
| `stall.py`、`stall_door.py`、`stall_manager.py`、`stall_queue.py`、`stall_events.py` | 隔間、門物理、隔間管理、每間的隊伍；隨機事件（B3：馬桶阻塞、故障，跨節延續） |
| `caught.py` | 進異性廁所被 NPC 看到就失敗（B5） |
| `urgency.py`、`rewards.py`、`achievements.py`、`hud.py`、`game_session.py`、`leaderboard.py` | 便意（G4-4：從 0 開始、上課加）、減便意的獎勵（G4-4：`Reward` 子類別）、成就（G4-8：19 個每局各一次、各減 5%，另 2 個過關時判定只記名稱；只顯示名稱）、選單按鈕的位置與點擊（`menu3d` 畫）、每局紀錄、排行榜（G1，`saves/leaderboard.json`） |

## 主要陷阱

- 廁所布局：原本的正式廁所是 **V0**，只做 V5；V1～V4 已移除（RF-2a）。遊戲只剩大地圖（RF-2b-1）；V0 地圖只剩測試用，`RestroomTraffic` 的 V0 行為已在 RF-3a 刪除。
- 亂數有種子，測試依賴抽取順序。改 NPC 生成或行程時不可改變 RNG 抽取順序；新的隨機性用獨立種子（以 NPC ID 等為種子）。
- 位置 ID 一律用 `map_data` 的函式產生（`hallway_id`、`restroom_id`、`floor_of`），不要手寫字串。
- 座標不寫死：舊版集中在 `map_data.py`；廁所裡 NPC 的走道、隊伍、出入口從 `restroom_layout` 物件讀，不假設廁所朝哪個方向，比較位置用投影（`along`、`across`、`depth`）。
- NPC 行程狀態只用 `trip.enter(phase)` 改變；新增狀態要同時改 `TRANSITIONS`、`RestroomTraffic._steps` 與 `docs/diagrams/npc_trip_states.md`。
- 大地圖找廁所交通用 `PlayScene.traffics()`／`SceneManager.school.traffic_at`。
- WSLg 無法鎖定滑鼠，不要用 `set_grab`。
- 測試中要讓 NPC 被擋住，讓擋路者站在 NPC 的目標點上，或用 `may_detour=False`。
- 其他機制（穿過保險、繞隊伍、預判、推門、撞人、教室前後門等）見 `docs/ARCHITECTURE.md`「實作慣例與細節」。
