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
- [x] 支援視窗調整大小並維持畫面比例
- [ ] 實作核心遊戲機制
- [ ] 完成遊戲測試

### 目前操作方式

執行 `python main.py` 開啟遊戲，在開始畫面選擇男性或女性角色。走廊使用 A/D 移動、Shift+A/D 跑步；靠近廁所入口後按 E 進入或離開。廁所內使用 WASD 移動。視窗可調整大小或最大化，畫面維持 16:9 比例並在需要時保留黑邊。

男性角色從第 6 班出發，女性角色從第 1 班出發。學校走廊使用水平 Camera；廁所維持原有俯視地圖與碰撞。NPC、排隊、便意及隔間使用機制尚未實作。

## Course

AOOP Final Project
