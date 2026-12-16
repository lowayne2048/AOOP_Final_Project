# CLAUDE.md

AOOP 期末專題《等廁所模擬器》（Toilet Waiting Simulator）。Python 3.12、Pygame 2.6.1、pytest，開發環境 WSL。
Repository：lowayne2048/AOOP_Final_Project，分支 main。

新對話開始時先讀 `NOTES.md`（進度、待辦、已知問題）。已完成的版本改了什麼，依版本編號記在 `docs/CHANGELOG.md`（需要查舊版本時才讀）；階段提交後把該版本寫進去，`NOTES.md` 只留未完成的事與仍有效的決定。`docs/AI_PROJECT_RULES.md` 是同一套規則的完整說明（含遊戲設計原則），與本檔保持一致。規則變更時兩者一起更新。

## 回覆方式

- 繁體中文，專業、直接、精簡，不用 emoji。
- 使用者熟悉遊戲構想，Git／WSL／程式細節需要時再具體說明。

## 工作流程（必須遵守）

1. 每個階段：先提出具體計畫 → 使用者確認 → 實作 → 跑完整 pytest → 回報。例外（2026-12-13 使用者同意）：M1c 的美術階段只跑相關測試（`frontend3d/tests`、`tests/test_floor_plan.py`）與兩條 `replay` 路線，完整 pytest 留到 M1c-5 跑一次；期間若改到遊戲邏輯（NPC、便意、隔間、玩家移動等）仍要跑完整。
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
12. 行為改動要附數據：用暫時的 `git worktree`（放在 scratchpad，用完移除）跑改動前版本，與新版以相同腳本、種子、玩家位置對照（重疊幀數、穿過次數、回到教室人數、卡超過 5 秒次數）；只模擬相關樓層、多核心平行可大幅縮短時間（只跑一層樓時亂數順序與完整遊戲不同，新舊版要用同一腳本比較）。V5 的改動不必再附 V0（舊廁所）逐幀新舊比對（2026-12-11 使用者同意），V0 的自動測試照常要通過。
13. 新測試要確認真的測到改動：用 monkeypatch 把新功能關掉時應該失敗。
14. `/compact`、`/clear` 由使用者自行執行。使用者表示要 compact 或 clear 時，先確認 `NOTES.md` 已記下下一階段所需的資訊、規則改動已寫進 `CLAUDE.md` 與 `docs/AI_PROJECT_RULES.md`（只有文件改動未提交時先提交；未經手動測試確認的程式改動仍不提交，並在回覆中說明），再告訴使用者可以執行。

## 指令

- 測試：`.venv/bin/python -m pytest -q -n auto --dist worksteal`（平行執行，約 75～100 秒。系統沒有 `python` 指令。只跑單一檔案或少數測試時不必加 `-n`）
- 環境：只有一個 `.venv`（`.venv/bin/pip install -r requirements.txt`，含 Panda3D；A1 起不再用 `.venv3d`）。上面的測試指令也包含 3D 版（`frontend3d/tests`）
- Windows 測試副本：`tools/sync_windows.sh` 把 WSL 的版本單向覆蓋到 `C:\AOOP3D\code`；程式只在 WSL 改，不在副本改。執行（PowerShell）：`cd C:\AOOP3D\code; ..\.venv\Scripts\python.exe main.py --map`
- 執行：`.venv/bin/python main.py`；開發工具 `--debug`、`--seed N`、`--speed 1|2|4|8`、`--scenario 名稱`、`--list-scenarios`、`--layout 名稱`、`--list-layouts`、`--map [male|female]`（俯視版數字鍵 1～6，見 README「開發工具」）。`--map` 與 `--layout V5` 開 Panda3D 版（`--no-mouse-look` 改用拖曳）；加 `--debug` 或 `--speed` 有除錯工具（A2c，1～6 同舊版、7 陰影、8 逐像素光照、9 截圖；不加時數字鍵無作用）

## 架構

| 檔案 | 內容 |
|---|---|
| `main.py`、`game.py` | 進入點（`parse_args`）、視窗、主迴圈；開發工具模式下固定 1/60 秒一幀 |
| `debug_tools.py` | `DebugClock`（暫停、逐幀、快轉）、`DebugTools`（數字鍵、除錯顯示；只讀狀態） |
| `frontend3d/` | A1（原 `proto3d/`）：Panda3D 第一人稱，`main.py --map`、`--layout V5` 使用。只讀遊戲狀態，不寫回、不呼叫 `render()`；遊戲程式只有 `main.py` 匯入它。`game3d`（視窗與主迴圈）、`input3d`（按鍵轉成 pygame 事件）、`menu3d`（A2a：中文選單；按鈕位置讀 `hud.py`、`StartScene`，點擊轉成遊戲認得的滑鼠事件，規則仍在 `scenes.py`；只有「全螢幕」「離開遊戲」是 3D 版自己的）、`hud3d`（A2b：便意條、樓層、中文字幕與按鍵、小地圖；`scenes.py` 新增英文訊息或按鍵提示時，要在 `MESSAGES`、`KEYS` 補中文，測試會檢查；小地圖不顯示 NPC 與門的開關，只有除錯顯示開著時放大並畫上 NPC）、`debug3d`（A2c：`DebugTools3D` 數字鍵與 `DebugClock`，`DebugView` 面板、NPC 頭上標籤、地圖上的路線；時間由 `Frontend.step(dt, frames)` 控制；只讀狀態，除了暫停與凍結便意）、`screen2d`（畫文字與色塊）、`mouse_look`（滑鼠鎖定；WSL 會假裝指標有移動，所以停用）、`view3d`（每幀同步門、人、白圈、鏡頭）、`building3d`／`scene3d`（由地圖資料建方塊）、`garden3d`（M1c-1：1F 外的植物與公告欄）、`classroom3d`（M1c-2：教室的造型，位置仍讀 `floor_plan` 的設施；每間的書、書包、布告欄由各自的種子決定，不用遊戲的亂數；門的角度在 `floor_plan.DoorLeaf`，擋路的是沿門板的 5 小塊 `classroom_door`）、`hallway3d`（M1c-3：班級牌、廁所牌、走廊燈、公佈欄、消防栓箱；位置在 `FloorPlan.hallway`，只看得到，不擋路）、`restroom3d`（M1c-4：大地圖廁所的造型，位置仍讀 V5 的設施；東西都當成靠北牆畫好再轉到所在的牆；隔間門是 `StallDoorView`，門栓跟著 `lock_state`，外側看不出有沒有人）、`surroundings3d`（M1c-5：天空圓頂與遠景）、`sunlight3d`（教室地板與桌椅上的光斑，建場景時算好）、`outline3d`（描邊：看深度圖的全畫面後製）、`shapes3d`（教室、走廊、廁所共用的 `Shapes`、`Glazed`、`write`、`plain`）、`looks3d`（NPC-1：每個學生的長相；比例表在檔案開頭，依 `npc_id` 與 `walk_speed` 的獨立種子決定，不用遊戲的亂數；年級色依樓層）、`figure3d`（照 `Look` 做人形：`PARTS` 每個部位是繞關節轉動的節點，裙擺用頂點變形 `sway` 讓開大腿；高度照長相、寬深不超過碰撞身體；分步建立 `step()`，`View3D._make_ahead` 每幀做一點，避免 NPC 出現時卡頓）、`motion3d`（NPC-2：走路與站立的小動作；步伐依實際移動距離推進，著地的腳不滑動；暫停時定格；只讀位置；NPC-3 坐姿：`Seat`（高度、臀部在站立處後方多遠）、`seated_legs`、`Motion.back`，坐著時裙子換成 `Figure.sit` 的另一件）、`people3d`（面向；看不到的人也更新；NPC-3 `stall_seat`：使用隔間的人坐在馬桶上、面向門，遊戲裡仍站在 `npc_use_point`，只有畫面往後移）、`desks3d`（M4-4：坐在座位上的人，姿勢有聽、寫、滑手機、趴睡、隔走道聊天；坐定後合併成身體與頭兩塊，只有起身坐下時才動關節），`sight3d`（M4-3：只畫玩家看得到的 NPC：在鏡頭視錐內、沒有完全被牆擋住（精確計算，不是取樣）、別層只從樓梯開口看得到；伸手抬腳與影子算在 `REACH_PX` 內。隔板、門、欄杆一律當成看得穿。`View3D.npcs_about` 是可能看到的人與樓層，`shown_npcs` 是真的畫的；剛進入視線時 `Motion.take_up` 直接接在走路中）、`colors3d`（3D 場景的所有顏色；介面顏色仍在 `hud3d`、`menu3d`、`debug3d`）、`lighting3d`；`replay` 兩邊逐幀比對（兩條路線 `V5`、`stairs`；改動不該影響遊戲時 digest 要不變：`3b86eb06`、`db518bf1`，M4-2 起大地圖的 NPC 從教室走來）；`env`（Panda3D 設定、`load_pygame`）；量每幀時間用 `game3d --report`。試驗工具已在 A3b 移除 |
| `scenarios.py` | 固定情境（07T-2b）：`Scenario`、預放 NPC（`InStall`、`InLine`、`Leaving`、`Arriving`、`Returning`）、`ScenarioRun`（擺設）、`run_scenario`（無視窗檢查）；`main.py --scenario`、`--list-scenarios`；`tests/test_scenarios.py` 逐一跑，已知問題 xfail(strict) |
| `scenes.py` | `SceneManager`（場景、過場、樓層、每局狀態、NPC 更新、`bodies()`）、`HallwayScene`（每層一個）、`RestroomScene` |
| `transition.py` | `Transition` 基底（中點呼叫 `on_switch`）、`FadeTransition`（0.5 秒）、`StairTransition`（2 秒，期間便意用 STAIRS）。過場中玩家輸入被擋，其餘照常運作 |
| `map_data.py` | 所有座標常數：走廊、教室門、廁所、隔間、樓梯、NPC 走道與排隊位置；樓層與位置 ID（`hallway_id`、`restroom_id`、`floor_of`） |
| `game_map.py`、`map_renderer.py`、`camera.py` | 地圖碰撞、繪圖、走廊鏡頭 |
| `render_geometry.py`、`fp_camera.py` | 牆段（`GameMap.render_segments()`，含門板實際角度）與單條射線 `cast_ray`（測試檢查視線用）；`FirstPersonCamera`（位置、朝向、俯仰、眼睛高度，`RestroomScene.fp_camera()` 產生，3D 版讀）。A3a 移除了 Pygame 第一人稱（`fp_renderer.py`、`--pygame`、數字鍵 7～9），`render()` 只畫俯視；舊版用 `milestone-pseudo3d` 還原（`docs/DEVELOPMENT_HISTORY.md`）。顏色在 `frontend3d/colors3d.py`。`manager.first_person` 只決定移動與轉視角的方式。朝向是 `Player.yaw_deg`（-90 朝北），第一人稱時 `Player.update(facing_deg=...)` 依視角移動（朝北時與地圖方向完全相同）；轉向用左鍵拖曳（`SceneManager.handle_event`）與方向鍵（`turn_view`，`game.py` 每幀以真實時間呼叫）；M1a：上下看是 `Player.pitch_deg`（左鍵上下拖曳、↑／↓，±`FP_PITCH_LIMIT_DEG`，3D 版直接傾斜鏡頭）；進廁所時朝向設為 `Door.arrival_yaw_deg`。WSLg 無法鎖定滑鼠，不要用 `set_grab` |
| `restroom_layout.py` | R1d-2：NPC 在廁所走與排的幾何，全部用地圖座標、方向跟著設施（不建場景專屬座標框，將來合成大地圖）：`QueueLine`（隊首、方向、旁邊、隔間前緣；放在 `StallConfig.queue`，`StallQueue` 依它算站位）、`Lane`、`RestroomLayout`（`MapData.npc_layout`：走道、入口、出口）、`TailJoinLayout`（R1d-3b，V5：從隊尾排隊的布局，進來的路到觀察點、`in_lane`、`out_lane`、每間的 `exit_gaps`）；方向只能是軸向單位向量，投影 `along`／`across`／`depth` 不帶原點、`compose`／`point`／`level_with` 反算回地圖座標（只換號或換軸，浮點精確）；都有 `translated`，`MapData` 整張也有（R1d-2b，門的 `spawn`、樓梯的 `arrival` 不動）。`RestroomTraffic(layout=...)` 讀它（`self._ways`）。正式廁所由 `map_data` 常數建出；V5 由 `layout_prototypes` 建出；大地圖每間廁所各一份（`FloorPlan.npc_restrooms`）；V1～V4 與非廁所地圖是 None |
| `layout_prototypes.py` | R1d 男廁布局原型 V1～V5（`docs/R1D_LAYOUTS.md`）：尺寸常數放在這個檔案（原型的例外，正式採用後才搬進 `map_data.py`），每個布局放在現有廁所範圍內，多出來的部分是實心牆。`SceneManager(layout=...)` 只替換該實例的 2F 男廁；V1～V4 不建立它的 NPC 交通，V5 建立 `TailJoinTraffic`（R1d-3b；都先抽亂數種子，其他廁所的 RNG 不變），開局直接站在入口，在原型裡時間加速 `TIME_SCALE = 2`：玩家走路 140、跑步 500 px/s，NPC 依 `NPC.WALK_SPEED_M_S` 乘 `SPEED_SCALE`（120～160 px/s）；`main.py --layout`。隔間的隔板與前板放在 `MapData.partitions`（正式廁所也是，隔板前端底下的金屬腳是 `partition_foot` 設備）：`GameMap.walls` 合併牆與隔板，碰撞不分；第一人稱只把牆與出口當成到天花板的面，隔板、門、設備在牆前方由遠到近畫，高度見 `FP_PARTITION_HEIGHTS`、`FP_FIXTURE_HEIGHTS` |
| `floor_plan.py` | M 系列大地圖（M1b）：`floor_plan(floor)` 建一整層的 `MapData`（由左到右樓梯間、廁所、教室 ×6、廁所、樓梯間，走廊在下、女兒牆、牆外天空 `MapData.sky`、天花板 `MapData.ceiling_height`），回傳 `FloorPlan`（`classrooms`、`seats`（M1c-3：依班級順序，東邊是 1 班、西邊是 6 班，名稱用 `class_name`；舊版俯視走廊 `CLASSROOM_CENTERS` 仍是西邊 1 班）、`restrooms`、`stairwells`、`player_seat`）。廁所用 `layout_prototypes.v5_room(origin, mirrored, room_id, women)`（M1b.1：7.32 × 9 m，與教室同深；女廁鏡射、小便斗換隔間成 5 間加工具間（工具間在擋牆上方角落）、擋牆 `WOMEN_SCREEN_LENGTH`、洗手台在擋牆背面、排隊間距 `WOMEN_QUEUE_SPACING`），男女依 `LEFT_RESTROOM` 每層交錯。教室左窗右門（M1b.1）：黑板在右牆、開局朝東；窗是牆上真的開口（`_Floor.window`：牆斷開，`window_sill`、`window_lintel` 設施補上下段，窗台擋路，`window_mullion`、`window_transom` 是窗框；外牆外有天空），外牆 3 組、走廊側 2 組。門 2.4 m 高，門框與門上氣窗放在 `MapData.scenery`（M2a 由 `overhead` 改名：頭頂上方的東西，3D 畫、不擋路、俯視不畫）；天空離女兒牆與外牆 `SKY_GAP`（貼著會讓兩面深度相同而出現細刺）。`SceneManager(floor_plan=...)` 開局在座位（`_start_at_desk`），場景是 `FloorScene(RestroomScene)`：一個 `StallManager(any_restroom=True)` 管兩間廁所、整層一張畫布只畫視窗範圍。M2a：`FloorScene` 有三層的地圖（`plans`、`maps`），樓梯是 `MapData.steps`（`map_data.Step`，不擋路，高度在 `FP_FIXTURE_HEIGHTS`；樓層高 `FP_FLOOR_HEIGHT`、每階 `FP_RISER`）；玩家高度 `elevation` 取中心點下方與目前高度最接近的台階，平台左半屬下一層、右半屬上一層，過半層換樓層（`_change_floor` 只換地圖、隔間、`manager.floor`），眼睛 `eye_elevation` 平滑跟上並給 `FirstPersonCamera.eye_height`；梯段上自動俯仰為斜率一半（`STAIR_PITCH_DEG`，手動後保留 `MANUAL_PITCH_HOLD_S`）。M2b-1：樓梯間寬 3.6 m（`STAIR_WIDTH`：兩段 `FLIGHT` 1.5 m、矮牆 `WELL_WALL`、梯井 `WELL`），梯井矮牆 `well_wall_*` 沿兩段樓梯與兩端連成一條線（踏階上 1.0～1.15 m）；兩端樓梯都通到 4F 頂樓（`ROOF`、`MAP_FLOORS`；`_roof()`：沒有牆，`MapData.open_sky` 讓地平線以上是天空，開口圍 `stair_parapet`、`roof_guard`）；1F 樓梯下方可走進去，盡頭是儲藏間 `store` 與只供觀看的藍色鐵門 `store_door*`；樓梯反面是平滑斜面 `stair_slab_*`。M2b-2：建築兩端（走廊兩端、樓梯間朝外側）開放，1.3 m 女兒牆：水平的用 `parapet`、`stair_parapet_landing*`，沿樓梯的 `stair_parapet_up`／`_down` 是平滑斜線（使用者：不要一階一階）；斜的種類在 `map_data.FP_FIXTURE_RISES`（底、頂各自：y 小的那端比近端高多少），3D 用 `Box.rises`。M1c-1：1F 走廊沒有女兒牆，外面是步道與花圃（M1c-5：兩端沒有花圃，玩家停在地圖邊緣；頂樓四周有 `roof_parapet`）（`_Floor.outside`；1F 的 `walkable_bounds` 比其他層大），花草樹木在 `FloorPlan.garden`（只看得到，造型在 `frontend3d/garden3d.py`）。每層地圖只有自己的東西，3D 版把各層疊成一棟（`building3d.building_boxes`）。`main.py --map`；現有遊戲與測試不動 |
| `player.py`、`body_shape.py` | 玩家移動、推門、被 NPC 擋（`obstacles`）；原型裡的人形身體（`set_body`、`turn_body`，R1d-1.4，正式遊戲是 24 px 正方形）。`body_shape` 是玩家與 NPC 共用的身體方向規則（R1d-3a） |
| `collision.py` | `Bodies`：每幀建一次的角色碰撞快照（`blocker`、`ahead`、`path_clear`、`is_free`、`velocity_of`、`walker_of`） |
| `npc.py`、`gender.py`、`behavior.py` | NPC → MaleNPC/FemaleNPC → 個性（Normal、Delinquent、Loner）；隔間內行為（一般、抽菸、吃東西）；台詞。R1d-3a：原型裡 NPC 可有人形身體（`set_body`，`rect` 依方向，`NPCWalker` 走路時轉向；`collision` 的 `ahead`、`path_clear` 依身體形狀），正式遊戲 `body` 是 None |
| `npc_walker.py` | `NPCWalker`：NPC 移動（走路線、前瞻繞行、讓路、穿過保險、`held_up_by_player`） |
| `npc_trip.py` | `TripPhase`、`TRANSITIONS`、`NPCTrip`（行程狀態機，`trip.walker` 負責移動）；狀態圖 `docs/diagrams/npc_trip_states.md` |
| `restroom_traffic.py` | `RestroomTraffic`：出發、選隔間、推門、排隊、使用、離開；每個狀態一個 `_step_*`（`_steps` 對照表）。「怎麼走」可由子類別覆寫（`_arrive`、`_route_to_line`、`_route_to_door`、`_exit_route`、`_rethink_exit`、`_must_wait_to_cross`，以及 `_walk_speed_range`、`_dress`） |
| `tail_join_traffic.py` | `TailJoinTraffic(RestroomTraffic)`（R1d-3b）：V5 照使用者動線圖 `docs/art_references/V5動線圖.jpg` 走：繞過擋牆到觀察點才選隔間、沿底部到隊伍那一列往上接隊尾或直走到門口、出隔間沿自己隊伍右側往下、從入口左半邊出去；隊伍依實際站的順序（`StallQueue.swap`）；人形身體與原型速度。07B-3a 的繞隊伍、繞整排在這裡關閉。R1d-3c-2a：玩家稍微偏離隊伍 1 秒內保留位置（`update_player`）；補位（`_move_up`，基底 `RestroomTraffic._move_up`）等前方的人走了半個身位才跟上、半速、玩家站到前方就退回原位。R1d-3c-2b：推門發現有人（`_found_taken`，基底照舊重新選）時，別間有人排就直接排這間，都沒人排就沿門與隊首中間那排去推最近的另一間。R1d-3c-2c：在隊伍之間改排別隊時用 `Router.way_to` 直接走到新位置；一樣短的隊伍選最近（`_one_of_the_shortest`）。R1d-3c-2d：玩家站進每隊下一個位置的發光圓圈（`player_spots`、`PLAYER_SPOT_RADIUS`，`RestroomScene.render` 以 `MapRenderer.draw_player_spot` 畫）才加入隊伍；R1d-3c-2e：只有站在自己位置的圓圈上才留在隊伍裡（前面的人往前移後，原本那格有 `MOVE_UP_GRACE_S` 3 秒寬限），離隊時後面的 NPC 說 `MOVE_UP_LINE`；白圈在從隊首算起站在隊伍裡的人之後（`_next_place`、`_settled`），NPC 站上自己的位置才移；玩家暫時不在自己圓圈上且身後沒人時只亮自己那格；插隊是擠進隊首前方半格（`SQUEEZE_CUT_INS`、`StallQueue.squeezed`），其他人站位不動，一次一個；有人擠在門前時出隔間的人只走到剛出門口（`_just_out_of`）。R1d-3c-2e.1：白圈位置 `_place_now`（前面的人還沒補上時在他實際位置後一格），蓋到 NPC 的白圈不畫（`_on_someone`）。R1d-3c-2e.3：插隊者面向門螃蟹走擠進去（`NPCWalker.faces`、`_crab_facing`）；白圈只算站進隊伍的人（`_has_room`），玩家先站進最後一格時路上的 NPC 重選（`_last_on_the_way`） |
| `floor_traffic.py` | M4-1：`FloorTraffic(TailJoinTraffic)`，大地圖每間廁所一個（`SceneManager._start_floor_traffic`）。一層樓是同一張地圖，NPC 走過門口時只換 `location`（走廊 ID ↔ 廁所 ID），位置不跳；`Bodies(spaces=...)`、`SceneManager.space_of` 說明哪些 ID 屬於同一層，同一層的人互相擋路。每間廁所的資料在 `FloorPlan.npc_restrooms`（`FloorRestroom`：只含該廁所的 `MapData`，所以 A* 只搜尋廁所；`npc_layout` 動線；門口外的位置）。隔間物件與整層的 `StallManager` 共用（`StallManager.only`）。女廁前兩排在擋牆後，走 `TailJoinLayout.behind`（`BehindTheWall`）。場景要找廁所交通時用 `RestroomScene.traffics()`／`SceneManager.traffic_at`，不要用 `traffic.get(stall_manager.restroom_id)`。M4-2：從座位出發、回到自己的座位（`_seats`），只在玩家看不到該座位時出現與消失；教室門一次只走一個方向（`DoorTurns`，同層兩間廁所共用）。M5-1：到觀察點時每條隊 `LONG_LINE` 人以上，按個性機率（獨立亂數）改去上下一層的同性廁所，每人一次：出廁所時行程交給那間的交通（`_hand_over`、`_visitors`），用完交回原本的交通走回座位；樓梯動線與台階高度在 `floor_stairs.py`，平台中線換樓層（`_climb`） |
| `classmates.py` | M4-4：開局時玩家那一班 35 個座位坐 28 人（男女各半，用不取走遊戲亂數的獨立種子），`FloorWays.seated`、`home`。坐著的人是 `NPC` 但不走動、不碰撞；出發時走動的 NPC 用同性別同個性的同學（`NPC.looks_like`），看得到也起身（`GET_UP_S` 1.3 秒），回來就坐下、行程結束（其他班回來的人坐到玩家看不到為止，`FloorWays.let_go`） |
| `classroom_ways.py`、`floor_walker.py`、`player_sight.py` | M4-2（大地圖廁所以外）：`ClassroomWays` 每班一張路網（桌間走道、前後通道、兩扇門；座標由 `FloorPlan.seats` 與教室範圍算，尺寸在檔案開頭），`FloorWays` 每層一個（走廊靠右兩條車道、`way_out`／`way_home` 找沒人站著的最短路、座位占用 `taken`）；`FloorGround` 是走廊與教室的牆與設施（分格查，`Bodies` 的走廊 ID 用它）；`FloorWalker(RoutingWalker)`：廁所外不進牆，被站著的人擋 0.5 秒就換路線（`other_route`：另一條走道或另一扇門），不用 A*；`player_sight.sees`：視角加 15 度內、沒有牆擋住就算看得到，窗戶與門口看得穿。NPC 的座位、走廊偏移用自己的亂數（`seat_order`），不動遊戲的抽取順序 |
| `walk_grid.py`、`queue_space.py`、`routing_walker.py` | R1d-3c（只在 V5）：被擋時用 A* 找另一條路。`WalkGrid`（4 px 格子，牆與設施預先算、身體直放／橫放各一份）、`Obstacles`（每次搜尋疊上人、門、成本）、`find_path`、`smooth`；`QueueSpace` 收集隊伍佔的空間（A* 穿過成本高）；`Router`（每間廁所一個）與 `RoutingWalker(NPCWalker)`：被擋 0.5 秒或擋路的人已站定才找，找不到等 1 秒再試，繞過後接回原路線；進度依「沿路線還剩多遠」。`NPCWalker._find_another_way` 是掛勾（預設不做事），`RestroomTraffic._walker_for` 決定用哪種 walker。R1d-3c-1.1：A* 的狀態是（格子、身體直放／橫放），往 x 走要橫放、往 y 走要直放、斜走兩種都要放得下，只在兩種都放得下處轉身；直線檢查是精確計算（`WalkGrid.walks_clear`）；M4-3 把建格子與 `find_path` 改快，結果必須與逐格 `open` 檢查完全相同（測試會比）；目標被封閉時先用 `_cut_off` 判定沒路，不搜整個房間。V5 的 NPC 絕不進牆：`NPCWalker._walks_into_wall`／`_on_wall` 掛勾（預設不做事），`RoutingWalker` 收回進牆的一步並用 A* 找路；新路線（`waypoints` 被換掉時）走之前由 `Router.through_walls` 修掉穿牆的段；終點被佔時 `instead_of_end` 給另一個終點 |
| `traffic_settings.py` | `TrafficSettings`、各樓層設定、男廁尖峰、`traffic_settings(restroom_id)` |
| `stall.py`、`stall_door.py`、`stall_manager.py`、`stall_queue.py` | 隔間狀態、旋轉門物理、隔間管理、每間 FIFO 隊伍 |
| `urgency.py`、`hud.py`、`game_session.py` | 便意、介面、角色與每局紀錄 |
| `tests/` | pytest，約 1380 個測試（含 `frontend3d/tests`） |

## 實作慣例與陷阱

- 廁所布局（2026-12-11 使用者決定）：原本的正式廁所稱為 **V0**；V0～V4 不再開發，之後只做 V5（`--layout V5`）。改 `layout_prototypes.py` 時不必維持 V1～V4 的結果（使用者：不要再理 V1～V4），V0 的自動測試照常要通過。

- 亂數有種子，測試依賴抽取順序。改 NPC 生成或行程時不可改變 RNG 抽取順序（例如教室門口被擋時，NPC 在教室裡等，location 為 None，而不是延後抽籤）。
- 碰撞的脫困規則：已重疊的角色可以往遠離方向移動，不會被鎖死。
- NPC 的穿過保險（被 NPC 擋住且 1.5 秒沒有離目標更近，計時用 `stuck_s`，07B-2）永遠不穿過玩家；排隊移動與走廊排隊時關閉；擋路者本身（或它前面那串人）被玩家擋住、或 0.5 秒內被玩家擋過時也不啟動，只等（`held_up_by_player`，07A-2.1／07C-1.1）。
- NPC 繞完路會先回到原路線（`_rejoin`），路線點只在沿「目前這段」走過了才丟掉（`_passed`）；接近較慢的 NPC 會減速（`_pace`，`SLOW_DOWN_*`），繞路與穿過時不減速（07B-2）。
- 隊伍（07B-3a）：加入隊伍時，下方入口有人站著就改從上方那一排走（`_approach_row`）；排隊者先沿旁邊那一排走到自己位置再踏進去。被站在隊伍裡的人擋住 0.3 秒：只是擦邊就先退開；橫越 2 人以下的隊伍就繞隊尾；更長的隊伍用 `StallQueue.open_gap` 讓擋路者和後面的人各退一個身位（不移動玩家；隊尾後面是牆時不開），通過後或 3 秒後關閉（`_get_past_a_line`、`_close_gaps`）。07B-3a.1：玩家站在隊首到隔間門之間時隊首不上前（`_player_at_door_front`）；在隔間門前那一排被站著的人擋 1 秒，從該排第一個空位或隊尾後方繞過（`_get_past_a_blocked_row`）。
- 廁所內預判（07B-3a.2）：`NPCWalker.still_s`／`SceneManager.player_still_s` 記站著多久（`Bodies.still_s_of`）。廁所內停在站著的人前方 `HOLD_GAP`（旁邊貼著的人不算）；前方的人站滿 `SETTLED_S` 就提前開始繞隊伍／繞整排（`_in_the_way`）。繞行結束（`trip.way_round_end`）後依當下位置重新規劃（`_replan_after_way_round`）；走道左側要出去的直接走向寬出口（`_exit_route`、`RESTROOM_EXIT_SPAN`）。沿繞行路線走時不累計 `stuck_s`。
- NPC 非全知（07D-2）：門關著的隔間裡有人看不到（`_hidden_inside`），要推門才知道；走向隔間途中依 `_looks` 看到的情況重新判斷。
- 隔間門（07D-1）：推門方向依面板目前角度（`StallDoor.opening_direction`），半開的門可從斜面推開。
- 測試中若要讓 NPC 被擋住，讓擋路者站在 NPC 的目標點上，或用 `may_detour=False`，否則 NPC 會繞過去。
- NPC 行程（07B-1）：狀態只用 `trip.enter(phase)` 改變（不在 `TRANSITIONS` 內會丟 `InvalidTransition`），新增狀態要同時改 `TRANSITIONS`、`RestroomTraffic._steps` 與狀態圖。移動狀態（`blocked_by`、`blocked_s`、`passing_through`、`pass_throughs`、`velocity` 等）在 `trip.walker`；`trip.waypoints`、`trip.walk`、`trip.walk_to` 轉給 walker。`Bodies` 只看 walker（`walker_of`）。測試要從中途狀態開始時直接設 `trip._phase`。
- 走廊與廁所的座標、走道、排隊位置集中在 `map_data.py`，不要在其他檔案寫死數字。廁所裡 NPC 的走道、隊伍、出入口改從 `restroom_layout` 物件讀（`stall.queue_line`、`map.npc_layout`，R1d-2），不要再直接用 `STALL_QUEUE_*`、`RESTROOM_NPC_*` 常數，也不要假設廁所朝哪個方向（R1d-2b 起 `restroom_traffic.py` 也是）。比較位置用投影（`along`、`across`、`depth`）的原始值比，不要先減原點；`tests/test_restroom_translation.py` 檢查平移後 NPC 逐幀相同（V5 在 `tests/test_tail_join_traffic.py`）。
- 樓層（07A）：1F～3F，玩家在 2F（`HOME_FLOOR`）出發。2F 沿用無後綴 ID（`"hallway"`、`"mens"`、`"womens"`），其他樓層加後綴（`"mens-3F"`、`"hallway-1F"`）。位置 ID 一律用 `map_data` 的函式產生，不要手寫字串。
- `_start_npc_traffic` 先建立 2F 的交通，其他樓層在後，以保持 2F 的 RNG 抽取順序。
- 教室有前後門（07C-1）：`classroom_doors_x(n)` 回傳（前門, 後門），`classroom_door_x(n, toward_x)` 回傳離目的地較近的那扇；玩家從後門出發。
- 玩家撞到 NPC（07C-3）：`Player.bumped` 記下這次移動撞到的 obstacles 索引，`SceneManager.player_bumped` 處理新的接觸（每個 NPC 冷卻 1.5 秒）：NPC 說 `BUMP_LINE`、暫時性便意 +`bump_walking_penalty`／`bump_running_penalty`（`UrgencySettings`）、玩家踉蹌 `BUMP_STAGGER_S`。
- 各樓層、男女廁的 NPC 設定由 `traffic_settings.traffic_settings(restroom_id)` 決定（`FLOOR_TRAFFIC_SETTINGS`、男廁尖峰 `MENS_ARRIVAL_CURVE`、下課長度 `BREAK_LENGTH_S`）。
