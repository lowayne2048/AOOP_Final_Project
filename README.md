# AOOP_Final_Project
這是AOOP期末專題
# Toilet Waiting Simulator

等廁所模擬器是 AOOP（物件導向程式設計）課程的期末專題，使用 Python 與 Pygame 開發。

## Project Overview

本專題以等待廁所為主題，透過遊戲模擬排隊與廁所使用的情境。

詳細遊戲規則、物件設計及預計功能請參考 [PROJECT_PROPOSAL.md](PROJECT_PROPOSAL.md)。

## Technologies

- Language: Python
- Game Library: Pygame
- IDE: Visual Studio Code
- Version Control: Git / GitHub

## Getting Started

### 1. Create a virtual environment

```bash
python3 -m venv .venv
source .venv/bin/activate
```

### 2. Install Pygame

```bash
python -m pip install pygame
```

### 3. Run the game

```bash
python main.py
```

## Development Status

目前處於初期開發階段。

- [x] 完成遊戲企劃
- [x] 建立 GitHub Repository
- [x] 建立基本遊戲視窗
- [x] 建立開始畫面與角色選擇
- [x] 建立學校走廊、Camera 與男女廁靜態地圖
- [x] 實作走廊移動、跑步、碰撞與 E 鍵場景切換
- [x] 實作 Stall / NPC 資料模型、隔間互動、門板與動態碰撞
- [x] 支援視窗調整大小並維持畫面比例
- [x] 實作便意系統、HUD、暫停與失敗／重新開始
- [ ] 完成遊戲測試

### 目前操作方式

執行 `python main.py` 開啟遊戲，在開始畫面以 A/D 或方向鍵選擇角色，再按 Enter 確認；也可直接點擊角色。走廊使用 A/D 移動、Shift+A/D 跑步；靠近廁所入口後按 E 進入或離開。廁所內使用 WASD 移動，靠近隔間按 E 敲門、按 F 拉門。Esc 開啟暫停選單；暫停時 Restart 會先詢問是否放棄本局。

男性角色從第 6 班出發，女性角色從第 1 班出發。學校走廊使用水平 Camera；廁所維持原有俯視地圖與碰撞。NPC 自動移動、排隊及實際使用隔間流程尚未實作。

### 隔間互動 Debug 驗收

正式遊戲預設不生成測試 NPC。手動驗收時，可在 `main.py` 將 `Game()` 暫時改為 `Game(debug_stalls=True)`：男廁第 2 間為上鎖占用、第 3 間為未上鎖抽菸占用；女廁第 2 間故障、第 3 間清潔中。男廁第 1 間及女廁其他隔間可用於測試空隔間。驗收完改回 `Game()` 即恢復預設的 Debug 關閉狀態。

### 便意、暫停與失敗

遊戲開始後，基礎便意由 30% 起，每秒至少增加 0.15%；實際移動速度會將基礎增速連續提高，走路倍率為 1.1、跑步倍率最高為 1.2。暫時性便意在走路時每秒最多增加 0.25%、跑步時最多增加 0.9%，上限為 60%；只有角色實際靜止時才會以每秒 1.5% 恢復，移動中不恢復。移動量以碰撞處理後的角色位移計算。

總便意達 100% 或確認放棄時本局失敗，並計入角色挑戰紀錄。Game Over 會在 5 秒後自動 Retry；R 立即 Retry 並保留角色與失敗次數，Esc 或 Change Character 返回角色選擇並清除紀錄。進度條藍色代表基礎便意、橘色代表暫時性便意；80% 起顯示警告。樓梯倍率目前僅保留設定，尚未實作樓梯場景。

## Course

AOOP Final Project
