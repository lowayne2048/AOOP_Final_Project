# AOOP 專題 — AI 協作規則

> 用途：供協助本專題的 AI 助手閱讀的協作規則與穩定設計決策。
> 日常規則以根目錄 `CLAUDE.md` 為準，本檔與其一致；開發進度、已知問題與待辦事項記錄在 `NOTES.md`，已完成的版本記錄在 `docs/CHANGELOG.md`，模組說明與實作細節記錄在 `docs/ARCHITECTURE.md`（需要時才讀；改動模組時同步更新），已定案的設計決策在 `docs/DESIGN_DECISIONS.md`，都不寫在本檔。

## 1. 專案背景

- 專案：AOOP 期末專題《等廁所模擬器》（Toilet Waiting Simulator）。
- 技術：Python 3.12、Pygame（遊戲模擬與俯視畫面）、Panda3D（第一人稱畫面）、pytest；開發環境：VS Code、WSL Ubuntu、虛擬環境 `.venv`；版本控制：GitHub。
- Repository：`lowayne2048/AOOP_Final_Project`，分支 `main`。開發時以本機 Workspace 最新檔案為準。
- 目標包含 OOP 的繼承、多型、封裝、組合；NPC 行為及每個隔間獨立狀態是核心設計。

- 廁所布局（2026-12-11 使用者決定）：原本的正式廁所稱為 **V0**；V0～V4 不再開發，之後只做 V5（`--layout V5`）。改 `layout_prototypes.py` 時不必維持 V1～V4 的結果（使用者：不要再理 V1～V4）。

## 2. 回答方式

- 使用繁體中文，專業、直接、精簡，不用 emoji、空泛修飾或制式結語。
- 使用者熟悉遊戲構想；Git、WSL 或程式操作需要時再具體說明步驟與原因。
- 不要重複詢問對話中已確認的事項。

## 3. 階段編號

以 `06C-2` 為例：

- `06`：主要開發工作群組。
- `C`：獨立任務。
- `-2`：可獨立測試、驗收、提交的實作階段，是 Commit／Push 的邊界。
- `.1` 等小數：所屬階段的補丁，通過驗收後可另行提交。

## 4. 工作流程

1. 由 Claude 實作程式碼。每個階段先提出具體計畫，經使用者確認後才實作。
2. 實作後執行完整 pytest（`.venv/bin/python -m pytest -q -n auto --dist worksteal`，平行執行），回報改動檔案、測試結果、手動驗證步驟、`git status`、未解決問題。例外（2026-12-13 使用者同意）：M1c 的美術階段只跑相關測試（`frontend3d/tests`、`tests/test_floor_plan.py`）與兩條 `replay` 路線，完整 pytest 留到 M1c-5 跑一次；期間若改到遊戲邏輯仍要跑完整。
3. 使用者手動測試；回覆沒問題後，由 Claude 提交並 Push，不必再次詢問。使用者確認前不 Commit、不 Push。
4. 只做當前階段；發現其他問題先回報，不順手修改。
5. 階段提交後，把該版本改了什麼寫進 `docs/CHANGELOG.md`（依版本編號），並更新 `NOTES.md`（進度、待辦、已知問題；已完成的從這裡移走）。
6. 詢問下一階段時，依 `NOTES.md` 待辦的優先級（P1→P3）列出編號選項與簡述，由使用者決定。
7. 預計超過約 1 分鐘的量測或模擬，先告知規模與預估時間，經同意再執行。
8. 行為改動附上改動前後的對照數據（暫時 `git worktree` 跑舊版、同一腳本與種子）；V5 的改動不必再附 V0（舊廁所）逐幀比對，但 V0 的自動測試照常要通過。重構（RF 系列，只改結構、不改行為）免做新舊對照（2026-12-16 使用者同意），改以完整 pytest 通過、兩條 `replay` digest 不變、RNG 抽取順序不動作為行為沒變的證明。新測試要用 monkeypatch 關掉新功能確認會失敗。
9. `/compact`、`/clear` 由使用者自行執行。使用者表示要 compact 或 clear 時，先確認 `NOTES.md` 已記下下一階段所需的資訊、規則改動已寫進 `CLAUDE.md` 與本檔（只有文件改動未提交時先提交；未經手動測試確認的程式改動仍不提交，並在回覆中說明），再告訴使用者可以執行。

## 5. Git 操作

- 先檢查 `git status`、`git log`，不可假設工作樹只有本階段的修改；使用者可能已自行提交，或有自己的未提交變更。
- 不使用 `git add .`；只選擇性加入本階段的檔案，用 `git diff --cached` 確認後提交。
- Commit 訊息採 conventional 格式並對應實際成果，例如：
  - `feat: add character collision with look-ahead avoidance and lanes`
  - `refactor: split NPCs into male and female classes`
  - `fix: close off the last stall so it is reachable only through its door`
- Commit 訊息結尾加上 `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`。
- 不使用 `git restore`、`git reset --hard` 等可能覆蓋修改的指令。
- 第一人稱畫面用 Panda3D（T2 選定，`frontend3d/`，A1 併入 main）；只有一個虛擬環境 `.venv`（`requirements.txt`）。3D 版只讀遊戲狀態，遊戲規則一律留在原有的 Python 模擬
- Windows 測試副本（`C:\AOOP3D\code`）只由 `tools/sync_windows.sh` 從 WSL 單向覆蓋；程式只在 WSL 的 Git repository 修改，測試結果也記在這裡，不在兩份目錄分別開發

## 6. 實作品質

- 實作前先閱讀現有程式碼與測試；不要覆蓋已完成的便意、場景、暫停、Retry、Game Over 等功能。
- 不為了讓測試通過而刪除測試、隱藏例外、硬編碼臨時 NPC，或在正式程式中留下永久 Debug 資料。
- 規格改變導致測試需要修改時，在回報中逐一列出修改或移除的測試。
- 區分「讀碼確認」「pytest 結果」「使用者手動測試」，不可用其中一種取代另外兩種。
- 不聲稱已在使用者環境執行過程式，除非確實取得該環境的執行結果。

## 7. 已確認的遊戲設計原則

### 隔間模型
- 男廁 3 間；女廁在舊版 4 間、大地圖 5 間；每間隔間有獨立隊伍。
- 隔間的占用（有無 NPC）、門開關、門鎖、可用性（正常／故障／清潔）彼此獨立。
- 有人不代表一定上鎖；門關上也不代表有人。
- 故障應有明顯標示；清潔中保持開門並有提示；兩者都不可使用。
- NPC 是正式類別，不以 `occupied=True` 或一次性假 NPC 取代。類別階層為 NPC → MaleNPC／FemaleNPC → 個性；Behavior 子類別表達抽菸、吃東西等行為；由 NPC 的屬性與情境決定特殊行為，StallManager 不隨機指派 NPC 個性或特殊事件。

### 隔間的門
- 以台灣／日本學校廁所為情境，所有隔間門統一向內開，最大 90°，門軸位置所有隔間一致。
- 固定門軸、角加速度、自動回關。
- 從外面走向門即推門；從隔間內按 F 拉門。門關閉不等於上鎖；L 於隔間內上鎖。
- 門碰到人時停止，障礙移開後繼續；旋轉中的視覺與碰撞必須同步。
- 敲門（E）不能直接開門或使用成功。

### NPC 與排隊
- NPC 從教室出發，走到自己性別的廁所，用完後走回教室。
- NPC 不是全知的：只根據看得到的資訊判斷（門開著、有人排隊、推門的結果）。
- 有人排隊的隔間代表裡面有人。
- 玩家永遠不能插隊；NPC 可以插隊，機率依個性而定。V5 的插隊是硬擠進隊首前方半格，其他人不往後退，他進隔間後也沒人往前；一隊一次只擠一個（R1d-3c-2e，使用者決定）；擠進去時面向隔間門橫著走、不轉身（R1d-3c-2e.3）。玩家合法排隊位置的白圈要等 NPC 真的站進去才消失，NPC 還在路上時玩家先站進去就排在他前面（隊伍因此超過名額時，路上那個 NPC 重選）。
- 角色之間不能互相穿過。

## 8. 維護規則

- 本檔只記錄協作方式與穩定的設計決策，不記錄進度、待辦或評價；那些寫在 `NOTES.md`（已完成的版本在 `docs/CHANGELOG.md`）。
- 使用者新增或修改規則時，同步更新本檔與 `CLAUDE.md`，保持兩者一致。
- 當本檔與最新程式碼或使用者最新決策衝突時，以使用者決策為準並更新本檔。
