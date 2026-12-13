# T1：Panda3D 可行性試驗計畫

> **歷史文件，已完成。** T2 選定 Panda3D（2026-12-12），A0～A3b 遷移完成；以下保留試驗前的寫法。各版本的結果見 `CHANGELOG.md` 的 T、A 系列；`proto3d/` 現在是 `frontend3d/`。

2026-12-12 由使用者與 Claude 討論後確認（使用者另與 ChatGPT 討論過）。本檔是 T1 的依據；各階段完成時的結果記在 `docs/CHANGELOG.md`。

## 決策狀態

- **最終引擎尚未決定。** T1 只是試驗，T2 才依實測數據與整合成本決定是否遷移。
- AOOP 課程對程式語言、遊戲引擎及第三方套件沒有限制，Panda3D 可以正式用於期末專題。
- M2b-2、M2c 暫停；M2b-1（`cd644be`）保留，不回退。M1c 延後到引擎確定之後。
- 有限強化學習（AI1：只決定 NPC 何時換隊）延後到基本遊戲流程完成之後；目前不安裝 RL 套件、不訓練。規則式 AI、狀態機、A* 保留。
- 不讓兩套渲染器長期並行開發：T2 必須選 A（遷移）或 B（保留 Pygame Pseudo-3D）。

## 為什麼要試

M2a、M2b-1 開始在自訂渲染器裡實作成熟 3D 引擎本來就有的功能：方塊頂面與底面、不同高度的遮擋、跨樓層投影、深度排序與共平面修正、物件專屬的渲染分類、大量效能最佳化。M2b-1 第一版樓梯間每幀 35～65 ms，最佳化後 5～15 ms（梯井往下 15.4 ms，接近 60 fps 的 16.7 ms），而且量的是 320×180 的內部解析度、還沒有 NPC 畫面。之後的 M2b-2、M2c、NPC 第一人稱顯示可能繼續增加複雜度。

## 環境

- **分支**：`t1-panda3d`（由 main 分出）。T1 的程式、測試、NOTES 紀錄都在這個分支提交，push origin t1-panda3d；main 保持不變，直到 T2 決定。
- **虛擬環境**：`.venv3d`（`/usr/bin/python3.12 -m venv .venv3d`），不動現有 `.venv`。`.gitignore` 加 `.venv3d/`。
- **可重現的相依**：`requirements-3d.txt` 固定版本：panda3d（T1-0 實際安裝的版本）、`pygame==2.6.1`、`pytest==9.2.0`、`pytest-xdist==3.8.0`（與 `.venv` 相同，模擬層的結果才可比較）。安裝：`.venv3d/bin/pip install -r requirements-3d.txt`。
- **測試隔離**：原型的測試放在 `proto3d/tests/`，其 `conftest.py` 在匯入不到 panda3d 時整個略過，讓 `.venv` 的完整 pytest 不受影響。原型測試以 `.venv3d/bin/python -m pytest -q proto3d/tests` 執行；正式測試照舊用 `.venv`。
- **WSLg 的 GPU**（T1-0 發現）：Mesa 預設選 llvmpipe（軟體算繪）；要設 `GALLIUM_DRIVER=d3d12` 才是 D3D12（Intel Iris Xe）。`proto3d/env.py` 的 `configure()` 在 WSL（有 `/dev/dxg`）自動設定；正式遷移時遊戲的進入點也要這樣做。
- 原型程式放在 `proto3d/`，正式遊戲（`main.py`、`game.py`）不 import 它；進入點 `.venv3d/bin/python -m proto3d.app`。

## 架構與分工

現有 Python 模擬是**唯一的遊戲狀態來源**；Panda3D 只負責 3D 場景與模型、鏡頭、光照與材質、深度緩衝與遮擋、人物與門板的呈現、視窗與輸入。不建立第二套遊戲狀態或碰撞系統（不用 Panda3D 的碰撞與物理）。

```
Panda3D（ShowBase）── 視窗、主迴圈（taskMgr）、輸入、3D 畫面、HUD
   │ 每幀
   ├─ InputAdapter：Panda3D 按鍵與滑鼠 → 以 pygame 按鍵常數查詢的 pressed_keys ＋ 合成的 pygame.event.Event
   ├─ SceneManager.update(dt, pressed_keys, mouse)   ← 現有程式
   └─ View3D.sync(scene_manager)：只讀狀態 → 更新節點
        ├─ 靜態幾何：換地圖時由 MapData 建一次，依材質合併（flattenStrong）
        ├─ 隔間門：每幀依 StallDoor 的角落設位置與朝向
        ├─ NPC：每人一個節點，位置與朝向取自 rect、body
        └─ 鏡頭：fp_camera()（玩家中心、eye_elevation、yaw、pitch）
pygame ── 只當函式庫（Rect、Vector2、常數），SDL dummy driver，不開視窗
```

依據（2026-12-12 檢查）：模擬層（`npc*`、`restroom_traffic`、`tail_join_traffic`、`collision`、`walk_grid`、`routing_walker`、`stall*`、`urgency`、`map_data`、`floor_plan`、`game_map`）沒有 `Surface`、`draw`、`blit`、`font`；用到的 pygame 只有 `Rect`、`Vector2`、按鍵常數。主迴圈每幀只呼叫 `update`、`handle_event`、`turn_view`、`render`。`MapData` 的矩形加上 `FP_FIXTURE_HEIGHTS`、`FP_PARTITION_HEIGHTS` 就是方塊；台階、平台、梯井矮牆、`Lifted` 也都是「矩形 + 高度」。

### 模擬層可以改，但結果不能變

「模擬層檔案零修改」不是絕對條件；可以提出唯讀介面、Adapter、拆分輸入與渲染介面。必須保證的是：**更換渲染器後，NPC 決策、碰撞結果、排隊順位、隔間狀態及遊戲規則沒有非預期的改變。**

驗證方法：**重播比對**。同一份錄製的輸入（每幀的按鍵、轉向、互動）、同一個種子、固定 dt（1/60 秒，同開發工具模式），分別在 `.venv` 無視窗執行與 Panda3D 前端執行，逐幀記錄玩家位置、NPC 位置與行程狀態、隊伍順序、隔間與門板狀態，兩份紀錄必須完全相同。Panda3D 正常遊玩時的 dt 是真實時間，比對時一律用固定 dt。

### 現有檔案的處理

| 類別 | 檔案 | 處理 |
|---|---|---|
| 保留 | `map_data`、`restroom_layout`、`layout_prototypes`、`floor_plan`、`stall*`、`npc*`、`npc_walker`、`npc_trip`、`restroom_traffic`、`tail_join_traffic`、`collision`、`walk_grid`、`queue_space`、`routing_walker`、`body_shape`、`urgency`、`game_session`、`traffic_settings`、`gender`、`behavior`、`game_map`、`player` | 照用；需要改時先提出，並以重播比對證明結果不變 |
| 保留、行為不變 | `scenes.py` | `update`、`handle_event`、`turn_view`、`fp_camera()` 照用，`render()` 不呼叫；需要時只加唯讀方法 |
| Adapter | `game.py` 的主迴圈與輸入、`hud.py`（畫在 pygame Surface 上）、`debug_tools.py` 的顯示、`transition.py` 的淡入淡出畫面 | T1 的 HUD 用 Panda3D 文字簡單顯示，或把 pygame HUD 上傳成貼圖（量成本） |
| 遷移後被取代 | `fp_renderer.py`、`fp_camera.py` 的投影、`render_geometry.py` 的射線與牆段 | 由引擎負責；`fp_camera` 的 yaw、pitch 約定保留 |
| 保留給 2D | `map_renderer.py`、`camera.py` | 俯視圖、小地圖、除錯 |

## 座標轉換

集中在一個 Adapter 模組（`proto3d/world3d.py`），只做模擬 → 畫面的單向轉換。Panda3D 是 Z 朝上、右手座標系，heading 0 朝 +Y、增加是逆時針；地圖是 x 向右、y 向下（南），50 px = 1 m。

- 位置：`X = x / 50`，`Y = −y / 50`，`Z = ((floor − 1) × 180 + 高度) / 50`（公尺）。
- 朝向：`H = −yaw_deg − 90`（yaw −90 北 → H 0；yaw 0 東 → H −90）。
- 俯仰：`P = pitch_deg`（往上為正）。
- 幾何直接以 Panda3D 座標產生，不用負縮放節點（y 翻轉會讓繞向相反）。

**必須以測試與畫面驗證，不只靠公式**（`proto3d/tests/`）：東西南北四個朝向、玩家 yaw 與 heading 的對應（鏡頭看向的世界點）、pitch 正負方向、不同樓層的世界高度、門板的旋轉軸位置、方向與角度（與 `StallDoor` 的角落比對）、NPC 身體朝向；另外每個階段附截圖。

## 鏡頭、輸入、門、碰撞

- 鏡頭每幀依 `scene.fp_camera()` 設定（已含 eye_elevation 與樓梯自動俯仰）；水平視角 80°，16:9。
- 輸入：維護「目前按下的鍵」，包成能以 `pressed_keys[pygame.K_w]` 查詢的物件，`Player.update` 與 `FloorScene` 的 `K_LSHIFT` 判斷不必改；左鍵拖曳與方向鍵 `turn_view` 照舊（WSLg 不能鎖滑鼠）；互動鍵以合成的 `pygame.event.Event` 交給 `handle_event`。
- 長期：不要一直依賴合成的 pygame 事件。T1 先用 Adapter 維持相容，並在 T2 報告評估：遷移時把輸入整理成與引擎無關的命令／狀態介面（例如每幀的移動軸、跑步、轉向量、互動命令）是否值得、要改哪些檔案（`Player.update`、`scenes.py` 的事件處理、`debug_tools`）。
- 隔間門：物理照舊由 `StallDoor` 計算，View3D 依 `stall.door.corners` 設定門板方塊。
- 碰撞：完全沿用 `GameMap`、`Bodies`、`WalkGrid`。

## 階段

每個階段照原本流程：計畫 → 使用者確認 → 實作 → 測試 → 人工驗收 → 提交（在 `t1-panda3d`）。樓梯原本排在最後（T1-4b），使用者決定提前到 T1-1 之後（T1-1b）：它是考慮換引擎的主要原因，方塊產生器做好後成本很低，不行就提早停止。

| 階段 | 內容 | 結束時回報 |
|---|---|---|
| T1-0 | 環境驗證：`.venv3d`、安裝 Panda3D、WSLg 開視窗、實際 OpenGL renderer 與是否硬體加速（不可只憑有 `libd3d12.so` 推定）、鍵盤、滑鼠、視窗縮放、Panda3D 與現有 pygame 模擬同一程序執行 | 可行與否（第一個停止點） |
| T1-1 | V5 靜態 3D 場景：牆、地板、天花板、隔間與隔板、馬桶、洗手台、小便斗、隔間門；自由鏡頭；不做正式材質。座標 Adapter 與其測試 | 截圖、節點與繪製呼叫數 |
| T1-1b（必要，原 T1-4b） | 簡化的雙折樓梯：上下兩段、中間平台、梯井與矮牆、上下樓板、跨樓層可見的幾何；從平台與梯井往上下看，遮擋是否由引擎正確處理。可取用 `floor_plan` 的樓梯資料；不建完整三層校園、不做 NPC 上下樓 | 截圖、與 M2b-1 同視角的時間；遮擋或效能不行就在這裡停下，不再投入輸入整合 |
| T1-2 | 接上 `SceneManager`：WASD、跑步、左鍵拖曳與上下看、玩家碰撞、門板旋轉、開關門、上鎖、使用隔間；不重新實作碰撞與隔間規則 | 重播比對、完整 pytest |
| T1-3 | NPC 簡單人形（讀現有座標與朝向）：跟隨、朝向、與牆和門板的遮擋、排隊與插隊從第一人稱可辨認；基本光照、材質、陰影；不做新 AI、動畫、美術 | 截圖、可讀性 |
| T1-4 | 效能與整合比較（見下） | 數據表 |
| T2 | 選型報告：A 或 B；A 附遷移分階段計畫 | 使用者決定 |

## 效能比較方法

- 同一台機器（i5-12500H、WSLg），1280×720 視窗，關閉垂直同步（Panda3D `sync-video 0`；Pygame 不限 tick）。
- 同一張地圖、同一個 NPC 種子、固定的錄製玩家路徑（約 20 秒：看門、看隊伍、走進隔間）；前 2 秒暖機不計；每種設定 3 次。
- 分開量測**模擬**（`SceneManager.update`）、**渲染**、**整幀**。GPU 是非同步的：CPU 提交完不等於畫面完成，Panda3D 的渲染時間以整幀牆鐘時間（連續多幀的吞吐）為準，並用 PStats（含 GPU timing，若驅動支援）對照；只看 CPU 提交時間不算數。
- 報告平均、p95、p99、最大值、明顯掉幀（超過 33 ms）的次數與最差情境；不只看平均 FPS。
- 變因：NPC 0、10、30 人；Pygame 現有 320×180 內部解析度，另加測 640×360；Panda3D 1280×720。**解析度不同要在每張表上標明**，不能把畫質不同的結果當成完全公平的效能比較；附並排截圖。
- 記錄：實際解析度、OpenGL renderer（硬體或軟體）、套件版本。若 WSLg 是軟體算繪，要區分環境問題與引擎本身的問題（必要時由使用者決定是否在 Windows 原生 Python 對照）。
- 量測或模擬預計超過約 1 分鐘時，先告訴使用者規模與時間。

## 通過、失敗、停止條件

**初步效能目標**：V5 加 30 個 NPC、1280×720，整幀 p95 ≤ 16.7 ms、p99 ≤ 25 ms；T1-1b 樓梯同樣 p95 ≤ 16.7 ms。

**偏向方案 A**（全部成立）：

- WSLg 下穩定執行、輸入正常、硬體加速（或軟體算繪下仍達到效能目標）。
- 達到效能目標。
- 重播比對完全相同；現有 pytest 全部通過。
- 樓梯與跨樓層遮擋不需要自訂排序或特例就正確。
- T2 的綜合評估（見下）認為長期成本較低。

**偏向方案 B**：

- 沒有硬體加速，軟體算繪下 V5 平均低於 30 fps，且使用者不採用其他執行環境。
- 整合必須改變模擬結果（重播比對無法一致），或必須建立第二套狀態。
- 效能、畫質或開發成本沒有明顯優勢。

**停止條件**：T1-0 不通過、修一次仍不通過就停止並回報；任何階段卡住就停下回報，由使用者決定；T1 最多到 T1-4，結束後必定進入 T2，不延長試驗。

## T2 的判斷項目（不只看 FPS）

畫面品質；立體場景（樓梯、門板、遮擋）的開發難度；既有模擬系統的保留程度；需要重寫的程式與測試（現有第一人稱像素測試約 30～40 個測試函式無法移植，其餘模擬測試保留）；三層大地圖的預估遷移成本；之後人物模型、動畫、光照與美術的製作難度；在其他電腦安裝與執行的可行性（相依套件、`requirements`）；輸入介面是否整理成與引擎無關。

## 不可行時

選 B：保留 `t1-panda3d` 分支作紀錄或刪除（由使用者決定），刪除 `.venv3d`；main 從未改動，直接恢復 M2b-2；T1 學到的東西寫進 NOTES。選 A：依 T2 的遷移計畫分階段合併回 main，`requirements` 與測試指令同步更新到 `CLAUDE.md`、`docs/AI_PROJECT_RULES.md`。
