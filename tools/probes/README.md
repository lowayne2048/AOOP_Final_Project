# V5 探查腳本（R1d-3c-2e／2e.1）

開發時用來重現與量測 V5 男廁 NPC 行為的腳本，不是 pytest 測試（不會被自動收集）。之後可作為自動測試或 NPC 移動訓練的基礎。從專案根目錄執行，前面加 `SDL_VIDEODRIVER=dummy`，例如：

```
SDL_VIDEODRIVER=dummy .venv/bin/python tools/probes/line_fidget_settle.py 20 500
```

| 腳本 | 用途 | 參數 |
|---|---|---|
| `v5_traffic.py` | 大地圖 2F 男廁（V5）整體人流：重疊幀、穿過次數、卡 5 秒、卡 10 秒、穿牆幀、回到教室人數、A* 次數與耗時；玩家位置用環境變數 `PLAYER=x,y`（大地圖座標，預設 `281,48`；`spawn` 為留在座位） | 種子（預設 1～8），每個 200 秒 |
| `v5_squeezes.py` | 同上，加計插隊擠入次數（固定 8 種子、玩家在 (290,110)） | 無 |
| `line_fidget_settle.py` | 玩家在第 2 間隊伍前段隨機亂動 60 秒（抵近 NPC、隔間的人不時出來），之後離開；20 秒後檢查每個 NPC 是否回到自己的位置、期間有沒有抖動 | 次數、玩家速度（500 跑步、140 走路） |
| `line_fidget_jitter.py` | 同樣亂動，回報第一次抖動或「前面沒人卻 5 秒不補位」的狀態（後者會把「玩家站在隊伍路上造成的連鎖等待」也算進去，要看印出的玩家位置判斷） | 次數、玩家速度 |
| `line_circles_on_npcs.py` | 玩家在隊伍裡亂動，回報白圈蓋到 NPC 身體的第一次狀態 | 次數 |
| `line_circles_missing.py` | 隊伍沒滿卻沒有白圈的幀數比例、超過 1 秒的次數；`off` 關掉「蓋到 NPC 不畫」比較 | `on` 或 `off` |
| `mutation.py` | Mutation 檢查：逐一套用 `cases` 裡的字串替換、跑 `T` 的測試、還原；每一種改法都應讓測試失敗。每階段改 `cases` | 無 |

用暫時 `git worktree` 比較新舊版時，把腳本裡的 `ROOT` 指向 worktree 即可（這些腳本以自己所在位置找專案根目錄，複製到 worktree 的 `tools/probes/` 下執行也可以）。
