# 等廁所模擬器（Toilet Waiting Simulator）

AOOP（物件導向程式設計）課程期末專題。Python 3.12 開發：遊戲規則全是 Python 模擬（Pygame 提供輸入事件與幾何運算），畫面是 Panda3D 第一人稱。

> 早餐店的冰奶茶，今天好像特別大杯。第一節課還沒上完，肚子就開始不對勁。下課鐘一響，大家都往同一個方向走……廁所。

你是一名高中生，肚子痛到快忍不住。整個學校的學生都會在下課時間去搶廁所，你要在 7 節下課內搶到一間隔間，把肚子拉乾淨。隔間有限，有人會鎖門、有人會在裡面待很久、有人會插隊；馬桶可能塞住，門可能故障。你看到的便意也不一定是真的。

企劃書見 [PROJECT_PROPOSAL.md](PROJECT_PROPOSAL.md)，企劃與實作的差異見 [docs/PROPOSAL_VS_IMPLEMENTATION.md](docs/PROPOSAL_VS_IMPLEMENTATION.md)。

**目錄**：[安裝與執行](#安裝與執行)｜[怎麼玩](#怎麼玩)｜[遊戲畫面](#遊戲畫面)｜[設計細節（劇透）](#設計細節劇透)｜[專案結構](#專案結構)｜[OOP 架構](#oop-架構)｜[技術特點](#技術特點)｜[與企劃書的差異](#與企劃書的差異)｜[開發者資訊](#開發者資訊)

## 安裝與執行

需要 Python 3.12。建議在 Windows 上玩（WSL 無法鎖定滑鼠，轉視角要按住左鍵拖曳）。

```bash
python3 -m venv .venv
source .venv/bin/activate          # Windows：.venv\Scripts\activate
python -m pip install -r requirements.txt
python main.py                     # 開始遊戲
python main.py --mute              # 不出聲
python main.py --mouse-speed 1.5   # 滑鼠轉視角的速度（預設 1，越大越快）
python main.py --no-mouse-look     # 改用按住左鍵拖曳轉視角
```

開發用的選項見[開發者資訊](#開發者資訊)。

## 怎麼玩

### 一局的流程

1. **封面**：按任意鍵或點一下。
2. **選角色**：走廊上有男廁門、女廁門、排行榜布告欄和緊急出口（離開遊戲）。用 A／D 或方向鍵選、Enter 確定，或直接點。
3. **開頭**：幾張照片交代劇情，接著鏡頭從操場飛進教室，落在你的座位旁。場景載入完以後，按任意鍵或點一下可以略過，照片和飛進教室各按一次。
4. **下課**：畫面只顯示「第 N 節下課」，沒有倒數計時。快上課時，學生會大批走回教室，這就是提示。
5. **上課**：下課結束（約 3 分鐘）會播上課過場，約 12 秒，按任意鍵或點一下可略過。上課時便意會增加，下一節下課你會回到座位旁，NPC 和隔間重新開始。
6. **結束**：過關時會沖水、歡呼，接著顯示成績單（結果、原因、撐到第幾節下課第幾秒、排行榜名次、達成的成就）。點一下或按 F 回到選角色畫面，5 秒後也會自動回去。

總共 7 節下課。第 7 節下課結束時還沒過關，就算忍不住。

### 操作

| 按鍵 | 功能 |
|---|---|
| 移動滑鼠 | 轉視角（WSL 或加 `--no-mouse-look` 時，按住左鍵拖曳） |
| W A S D | 移動 |
| 按住 Shift | 跑步（快，但便意漲得快，撞到人也比較痛） |
| 走向隔間門 | 推門（不用按鍵；門往內開） |
| K | 在隔間門外敲門 |
| F | 在隔間裡把門拉開 |
| L | 在隔間裡上鎖／解鎖（門要先關上） |
| E | 在隔間裡坐上馬桶 |
| 連按 E 或滑鼠左鍵 | 坐著時用力 |
| W A S D | 坐著時站起來（已經拉掉的不會回來） |
| M | 開關小地圖（只有地形和自己，不顯示 NPC 和門） |
| Esc | 暫停選單：繼續遊戲、略過這節下課、兜不住洗（直接放棄）、全螢幕、離開遊戲 |
| Alt+Enter | 切換全螢幕 |

### 怎樣算過關

1. 找到一間能用的隔間，走進去，讓門關上。
2. 按 L 上鎖（建議）。只關門也能開始拉，但沒鎖的門可能被 NPC 推開。
3. 按 E 坐上馬桶，然後連按 E 或滑鼠左鍵用力。需要按的次數和你當下的真實便意成正比，按得越快拉得越快（每秒最多算 10 下）。拉的過程中便意會跟著下降。
4. 拉完就過關。

要站到馬桶旁才坐得下。門沒關、隔間裡已經有人，或馬桶塞住了，畫面會說明原因。拉到一半可以按 WASD 站起來，已經拉掉的便意不會回來。沒拉完就上課，你會直接回到教室。

### 怎樣會失敗

| 失敗原因 | 發生情況 |
|---|---|
| 忍不住了！ | 真實便意到 100%；或大腸裡的史萊姆掉出肛門超過 3 秒；或第 7 節下課結束 |
| 兜不住洗。 | 在暫停選單選「兜不住洗」 |
| 被當成變態了！ | 在異性廁所被 NPC 連續看到 3 秒 |
| 上課鐘響時還在異性廁所 | 在異性廁所拉完，但上課前沒有走出那間廁所 |

### 便意與大腸

左上角的粉紅色大腸就是便意條，水藍色的史萊姆從腸子裡往肛門推進。**大腸顯示的不完全是真實便意**：它會突然暴衝、會自己退回去，有時比真實便意低，有時高。真實便意只會穩定上升，越接近 100% 就越危險。

- **真實便意**：每過一秒都會增加。走路、跑步、爬樓梯漲得比站著快；撞到人或撞牆會加一點；每次上課都會增加。坐在馬桶上時不會增加。
- **絞痛**：大腸會突然一陣一陣地蠕動，史萊姆衝到直腸附近進進退退，持續幾秒到十幾秒。絞痛時一直走動，史萊姆可能衝出肛門。**絞痛時最好停下來等它過去。**
- **預兆**：絞痛前 2～4 秒，肚子會咕嚕叫、大腸輕輕發抖。聽到咕嚕聲就準備停下。
- **假警報**：史萊姆有時會衝到肛門口又縮回去，不會讓你失敗。有些假警報前面也有咕嚕聲，有些沒有。沒有咕嚕聲就衝上來的一定是假警報。
- **撞到人或東西**：史萊姆會暴衝到很高，停一下才退回去。撞到的東西包括 NPC、牆、課桌椅、講桌、櫃子、校園的樹幹；門、灌木、球網、花圃不算。
- **上課後**：下一節下課開始時，大腸可能變好、變差，也可能直接衝到肛門口。
- **史萊姆掉出肛門**：括約肌會先張開，史萊姆接著掉出來。**只要停下不動，它就會縮回去**。連續超過 3 秒沒收回就失敗。只有在絞痛或撞到暴衝時繼續移動，才會掉出來。
- 提示文字：「快忍不住了！」在便意突然衝上來後出現；「憋回去了！」在史萊姆從肛門外收回時出現。

### 學校

- 教學大樓有 1F～3F 加頂樓。每層有六間教室、兩座樓梯，男女廁各一間。你從 2F 自己班的座位出發（男生 3 班、女生 4 班）。
- 每層樓的學生不一樣：
  - 1F（一年級）：人最多，不良學生最少。
  - 2F（二年級）：一般。
  - 3F（三年級）：人最少，但不良學生最多，常插隊、待很久、比較少鎖門。
- 男廁在剛下課和快上課時最擠。
- 第一節下課，你那層、你性別的廁所一定有幾間不能用（男廁 2 間、女廁 3 間）。可以考慮去別層。
- 可以走出教學大樓，到操場、跑道、球場、福利社、池塘、校門一帶。校門和後門關著，出不了校園。下課時也有不少學生出來，其他大樓的學生也在校園裡走動。
- 小地圖（M）只有地形和你的位置，看不到誰在哪裡、哪扇門開著。

### 隔間與門

- **門往內開**：從外面走向門就會推開；在隔間裡按 F 拉開；門會自己慢慢關上。
- **從外面看不出隔間裡有沒有人**。要知道有沒有人，只能推門、敲門（K），或看門前有沒有人在排隊（有人排的隔間一定有人）。
- 推到鎖著的門：「門鎖著。」
- 推開沒鎖、但有人的門：門會被推開、裡面的人會有反應，但你進不去。對方之後會把門鎖上。
- 敲門：沒人「沒有回應。」，有人會依個性回話，例如「有人，等一下！」「催什麼催？」「在努力了……」。
- 你躲在沒鎖的隔間裡時，NPC 也可能推開你的門。上鎖就不會。

### 隨機事件

- **馬桶阻塞**：從外面看不出來，NPC 和你都進得去，但不能用。馬桶裡有一坨彩虹色、有眼睛的 Q 版大便；按 E 會顯示「馬桶塞住了。」。通常是前一個用的人造成的，可能延續到下一節。
- **故障**：門推不開，門外貼著「故障」的紙，NPC 也不會去排。
- **長時間占用**：有些人在隔間裡待特別久（不良學生、孤僻學生比較常見）。從外面看不出來，只能從隊伍很久不動推測。

### 排隊

- 每間隔間門前各排一條隊。隊伍的下一個位置會在地上亮一個**白圈**，站進白圈才算加入隊伍，加入時一定排在最後面。
- 還在路上的 NPC 不算排隊：你先站進白圈，他就排在你後面。
- 排隊時要站在自己的白圈上。暫時離開位置時，那個位置會亮起提醒你回去。前面的人往前移後，你有 3 秒跟上。離開位置 3 秒，後面的人會說「你不排我就要往前了」，再過 2 秒就會補上你的位置。走進另一條隊伍會立刻放棄原本的位置。
- **你不能插隊；NPC 可以**（不良學生最常插，孤僻學生從不插）。插隊的人會硬擠進隊首和隔間門之間，先進隔間。
- 有 NPC 在排的隔間，門口有一道只擋你的隱形牆，門開著也進不去。隔間門前的走道可以橫著走過；但你停在隊首前面一兩秒，排第一的人就會把你推到旁邊（不良學生推得比較遠，便意也會上升）。你排第一、沒人排，或你先到門前時不受影響。
- NPC 不是全知的：他們和你一樣，只根據看得到的東西判斷。門開著而且裡面沒人就直接進去；門關著就推推看；隊伍都很長時，會考慮排隊、回教室，或冒險去別層的廁所，也會記得剛才看到哪間很滿。
- 角色之間不能互相穿過。你擋在 NPC 的路上，他會說「借過」；NPC 不會一直讓你，有時你得自己讓開。

### 異性廁所

可以走進異性廁所，但很危險：

- 同一間廁所裡、不在隔間內的 NPC，視野是前方 120 度，牆和隔板會擋住視線。被看到 1 秒，畫面會出現「被看到了！快躲起來！」，連續被看到 3 秒就失敗。躲進關著門的隔間就沒人看得到。
- 在異性廁所拉完還不算過關，要在上課前走出那間廁所，路上也不能被抓到。
- 你在異性廁所的隔間裡時，鐘響前 20 秒，除了正在用隔間的人，其他人都會離開那間廁所。這是溜出去的機會。
- 沒拉完就上課，下一節便意會額外增加。
- 在異性廁所裡、隔間外待著沒被發現，便意會下降（見下面的「獎勵」）。

### 獎勵與成就

有些行為會讓便意下降，遊戲不會告訴你降了多少：

- 在異性廁所裡、隔間外連續一段時間沒被發現（每次要撐得比上一次久）。
- 在同一條隊伍裡堅持 60 秒。
- 達成成就。每個成就只算一次，每局重新開始。達成時畫面上方顯示「成就達成：名稱」並響一聲，成績單會列出這局達成的所有成就。

| 成就 | 條件 |
|---|---|
| 頂樓的風 | 上到頂樓 |
| 廁所巡禮 | 走進 1F、2F、3F 自己性別的廁所 |
| 放風 | 走出教學大樓到校園 |
| 跑道上的便意 | 走上操場的跑道（或跑道內的球場、百米直道） |
| 先買包衛生紙 | 走到福利社門口 |
| 水聲好近 | 走到池塘邊的步道 |
| 差點翹課 | 走到校門 |
| 憋功三成 | 撐到第 4 節下課 |
| 閃避大師 | 一整節下課走了 60 公尺以上，沒撞到任何人或東西 |
| 定力 | 一次絞痛從頭到尾都沒有移動 |
| 敲門磚 | 敲過 5 扇不同的隔間門 |
| You can't see me | 在異性廁所、隔間外連續 10 秒沒被發現 |
| 橄欖球員 | 10 秒內撞到 3 個不同的人 |
| 狗屎運 | 連續兩次進到馬桶阻塞的隔間 |
| 懸崖勒馬 | 史萊姆掉出肛門 2 秒以上，又收回去 |
| 控分狂魔 | 大腸顯示 90% 以上，撐 20 秒 |
| 天荒地老 | 在同一條隊伍待 120 秒 |
| 頗有故人之姿 | 推開過某人沒鎖的門，之後的下課又在 3 公尺內遇到他 |
| 血海深仇 | 有人插隊插到你前面，之後的下課又在 3 公尺內遇到他 |
| 壓線 | 在下課最後 10 秒內過關（過關時判定，不減便意） |
| 一次就中 | 第 1 節下課就過關（過關時判定，不減便意） |

### 排行榜

選角色畫面的布告欄。成功的排前面，越早過關名次越高；失敗的排後面，撐越久名次越高。紀錄存在 `saves/leaderboard.json`。

### 小技巧

- 開局（第一節下課）幾秒內一定會絞痛。先停下來，等它過去再走。
- 不要一路跑。跑步讓真實便意漲得快，撞到人加的便意也是走路時的兩倍。
- 隊伍長不代表等最久，隊伍短也不代表裡面的人快出來。換隊伍時，原本的位置就沒了。
- 第一節下課你那層的廁所有幾間不能用。別層的廁所也許比較空，但爬樓梯也會讓便意上升。
- 真實便意越高，要按的次數越多。早點搶到隔間，拉起來也比較快。

## 遊戲畫面

| | | |
|---|---|---|
| ![封面](docs/screenshots/cover.jpg) | ![選角色](docs/screenshots/start.jpg) | ![教室](docs/screenshots/desk.jpg) |
| 封面 | 選角色：男廁門、女廁門、排行榜、緊急出口 | 下課鐘響，從座位出發；左上角的大腸正在絞痛 |
| ![走廊](docs/screenshots/hallway.jpg) | ![排隊](docs/screenshots/line.jpg) | ![跑道](docs/screenshots/track.jpg) |
| 走廊上去廁所的人潮 | 排隊：站進地上的白圈才算加入隊伍 | 走出教學大樓到操場，達成成就 |
| ![暫停](docs/screenshots/pause.jpg) | ![隔間](docs/screenshots/stall.jpg) | ![成績單](docs/screenshots/results.jpg) |
| 暫停選單 | 鎖門、坐上馬桶，連按用力 | 過關後的成績單 |

截圖由 `tools/readme_shots.py` 在遊戲裡實際執行拍下（種子 7）。

## 設計細節（劇透）

以下是遊戲裡的實際數字，給想了解設計的人看，玩之前可以跳過。數字來自目前的程式（`urgency.py`、`felt_urgency.py`、`rewards.py`、`stall_events.py`、`behavior.py`、`npc.py`、`traffic_settings.py` 等），之後可能再調。

### 真實便意（`UrgencySystem`）

- 從 0% 開始。基礎增加率設計成「整局站著不動，到第 6 節下課結束剛好 100%」：每秒約 0.046%。走路時基礎增加率乘 1.1，跑步乘 1.2，爬樓梯乘 1.3。
- 暫時性便意：走路每秒最多 +0.25%，跑步每秒最多 +0.9%，上限 60%；只有站著不動時才會以每秒 1.5% 消退。撞到人：走路 +3%、跑步 +6%，並踉蹌 0.3 秒。撞牆：走路 +1.5%、跑步 +4%。
- 每次上課 +10%（永久）。在異性廁所沒拉完就上課，再加 15%。
- 真實便意 = 基礎 + 暫時，到 100% 失敗。坐在馬桶上時不增加。
- 只有開發工具（`--debug` 時按 1）右上角的長條才是真實便意。

### 大腸顯示的便意（`FeltUrgency`）

- 跟著真實便意的曲線走，加上緩慢的起伏，偶爾像下載進度條一樣卡住一陣再追上。最低可以到 −40%（史萊姆退回升結腸）。
- 絞痛：第一節下課開頭 3～8 秒必定一次。之後平均間隔 60 秒，每次持續 6～16 秒，結束後至少 10 秒不會再來。第 2 節起，下課開頭有 40% 會在 3～8 秒內絞痛，否則第一次絞痛在 25～60 秒。絞痛時史萊姆在 85～97% 之間進退，走路再 +4%、跑步 +8%。每次絞痛前 2～4 秒有預兆。
- 撞到暴衝：衝到 85～95%，停 2～8 秒，停越久退越快。
- 上課後的變化：50% 變好（−20～60%）、35% 變差（+5～20%）、15% 衝到肛門口（95～99%），在 40 秒內淡掉。
- 假警報：平均每 90 秒一次（絞痛、冷卻、預兆、撞到暴衝時不會發生），衝到 97%，停 0.5～1.5 秒後以每秒 20% 縮回，一半有預兆。
- 上下限：真實便意到 80% 以後，大腸不會低於真實便意。平常最高 97%（括約肌開始打開）；只有絞痛或撞到暴衝時繼續移動，才會超過 100%。超過 100% 連續 3 秒失敗。
- 補差距：真實便意 70% 以上，而大腸比它低 10% 以上、又 10 秒沒撞到東西時，5 秒內安排一次絞痛。

### 獎勵（`rewards.py`、`achievements.py`）

- 在異性廁所、隔間外連續 3 秒沒被發現 −8%。下一次要 4 秒、再下一次 5 秒……，每次都 −8%。離開或被看到時，連續計時歸零，但「下一次要幾秒」整局累計。
- 在同一條隊伍堅持 60 秒 −5%。
- 每個成就 −5%（真實便意與大腸都減；大腸多減的部分在 20 秒內淡掉）。

### 拉肚子（`defecation.py`）

- 需要按的次數 = 坐下時的真實便意（每 1% 一下），最少 30 下；每 0.1 秒最多算一下。
- 開始拉只要門關著，不必上鎖。

### NPC 與廁所

- 一節下課 180 秒。NPC 的走路速度約是真人的兩倍（下課時間是壓縮過的）。
- 各層出發間隔：1F 4～9 秒、2F 7～15 秒、3F 10～20 秒；男廁在下課開頭與結尾更頻繁。
- 學生比例（一般／不良／孤僻）：1F 85／5／10%、2F 80／12／8%、3F 65／20／15%。

| 個性 | 鎖門 | 插隊 | 長時間占用 |
|---|---|---|---|
| 一般 | 80% | 5% | 不會 |
| 不良 | 50% | 30% | 50% |
| 孤僻 | 95% | 0% | 40% |

- 一般使用 12～35 秒，長時間占用 45～90 秒。
- 被推開門的 NPC，門關上 2 秒後會上鎖。NPC 推開有人的門會停約 1 秒，推不開停約 0.5 秒。
- 看到每條隊伍都有 2 人以上時，NPC 會比較「在這裡等」和「走去別層再等」哪個快，再用個人的動機值決定要不要冒險換層。記憶會過期，一節下課最多換 3 次。
- 每班有 6～10 人下課走出教學大樓；其中有人先上廁所再出去，有人快上課時才回來上廁所。

### 隨機事件（`StallEvents`）

- 第一節下課，你那層、你性別的廁所：男廁 2 間、女廁 3 間不能用（阻塞或故障各半）。
- NPC 用完隔間有 3% 會讓馬桶阻塞。排在你前面、用你排的那間的人是 12%。
- 每節開始時，阻塞的隔間：30% 繼續阻塞、40% 變故障、30% 恢復（你那層、你性別的廁所是 20%、60%、20%）。故障的隔間：50% 繼續、50% 恢復。同一間連續兩節不能用，第三節一定恢復。
- NPC 走進阻塞的隔間才會發現，只有他自己記得，別人不知道。

### 被看到（`caught.py`）

- 只有同一間廁所裡、不在隔間內的 NPC 會看到你。視野是前方 120 度：走動的看行進方向，排隊的看隔間門。中間有牆或隔板就看不到。
- 連續被看到 1 秒開始警告，3 秒失敗。警告後 2 秒內躲開，警告音效會停。

## 專案結構

這一節說明檔案放在哪、每個檔案負責什麼，方便找程式碼。執行時物件之間怎麼組合、怎麼繼承，見下一節「OOP 架構」。

```
AOOP_Final_Project/
├── main.py              進入點：解析啟動選項，開 Panda3D 視窗
├── *.py                 遊戲規則（模擬端，58 個模組，分組見下表）
├── frontend3d/          Panda3D 畫面（只讀遊戲狀態）：建築、人物、介面、聲音
│   └── tests/           畫面端的測試
├── tests/               模擬端的 pytest 測試
├── tools/               輔助工具：音效截取、開場照片、README 截圖、校園俯視圖、NPC 行為探查（probes/）
├── assets/              字型（fonts/）、開場照片（intro/）、音效（sounds/，來源見 CREDITS.md）
├── docs/                設計文件、版本紀錄、開發歷程、狀態圖（diagrams/）、README 截圖（screenshots/）
├── PROJECT_PROPOSAL.md  原企劃書
└── saves/               排行榜（執行時產生，不進 Git）
```

模擬端的模組都放在專案根目錄，依功能分組：

| 分組 | 檔案 | 負責什麼 |
|---|---|---|
| 進入點與開發工具 | `main.py`、`debug_tools.py`、`debug_scenarios.py` | 啟動選項；開發工具的時鐘（暫停、逐幀、快轉）；字母鍵的測試情境 |
| 遊戲流程 | `scenes.py`、`floor_scene.py`、`game_session.py`、`leaderboard.py`、`hud.py` | 遊戲狀態機（`SceneManager`）與選角色畫面；玩家在大地圖上的互動；每局紀錄與失敗原因；排行榜；選單按鈕的位置與點擊 |
| 玩家 | `player.py`、`body_shape.py`、`collision.py`、`bumps.py`、`caught.py`、`player_sight.py`、`fp_camera.py` | 玩家移動與推門；身體的方向；每幀的碰撞快照（`Bodies`）；撞人冷卻；在異性廁所被看到；某個位置看不看得到；第一人稱鏡頭 |
| 便意與獎勵 | `urgency.py`、`felt_urgency.py`、`defecation.py`、`rewards.py`、`achievements.py` | 真實便意；大腸顯示的便意（絞痛、假警報等）；坐上馬桶連按用力；減便意的獎勵；21 個成就 |
| 隔間與隊伍 | `stall.py`、`stall_door.py`、`stall_manager.py`、`stall_queue.py`、`stall_lines.py`、`stall_events.py` | 隔間的狀態與互動；會旋轉的門；一間廁所的所有隔間；每間隔間的隊伍；各隊伍與玩家的白圈；馬桶阻塞與故障 |
| NPC | `npc.py`、`gender.py`、`behavior.py`、`npc_trip.py`、`class_roster.py`、`classmates.py` | NPC 類別階層（性別 × 個性）；性別；隔間裡的行為；行程狀態機；每班名冊與學生編號；坐在座位上的同學 |
| NPC 移動與尋路 | `npc_walker.py`、`routing_walker.py`、`floor_walker.py`、`walk_grid.py`、`queue_space.py` | 走路、前瞻繞行與讓路；被擋時用 A\* 找路；大地圖上教室與走廊的走法；A\* 的格子；隊伍占用的空間 |
| 廁所交通 | `school.py`、`restroom_traffic.py`、`restroom_routes.py`、`line_walking.py`、`arrivals.py`、`restroom_outside.py`、`floor_journey.py`、`floor_stairs.py`、`restroom_choice.py`、`traffic_settings.py` | 全校的廁所與 NPC；一間廁所的 NPC 交通與它的組件（路線、隊伍裡的走法、新 NPC 與出發時間）；廁所外的走法策略；從教室到廁所、走樓梯換層；選哪一間廁所；各樓層的 NPC 設定 |
| 校園 | `outings.py`、`campus_walker.py`、`campus_sight.py`、`campus_plan.py`、`campus_ground.py` | 下課走出大樓的學生與其他大樓的學生；校園上的人怎麼走；玩家看不看得到校園；校園配置；校園的碰撞 |
| 地圖與幾何 | `map_data.py`、`floor_plan.py`、`layout_prototypes.py`、`restroom_layout.py`、`classroom_ways.py`、`game_map.py`、`render_geometry.py` | 位置 ID 與共用座標；每層樓的地圖；廁所布局 V5；廁所裡的走道、隊伍、出入口；教室與走廊的路網；碰撞地圖與撞牆；牆段與射線 |

畫面端（`frontend3d/`）：

| 分組 | 檔案 | 負責什麼 |
|---|---|---|
| 主程式與輸入 | `game3d.py`、`view3d.py`、`input3d.py`、`mouse_look.py`、`camera3d.py`、`world3d.py`、`env.py`、`replay.py` | 視窗與每幀流程；把遊戲狀態畫成 3D；鍵盤滑鼠轉成遊戲讀的輸入；滑鼠轉視角；鏡頭；地圖座標轉 3D 座標；顯示卡設定；逐幀重播與比對 |
| 建築與場景 | `building3d.py`、`scene3d.py`、`geometry.py`、`shapes3d.py`、`classroom3d.py`、`hallway3d.py`、`restroom3d.py`、`garden3d.py`、`surroundings3d.py`、`campus3d.py`、`campus_buildings3d.py`、`sports3d.py`、`campus_green3d.py` | 整棟大樓與樓梯；組成場景的方塊與門；幾何與形狀；教室、走廊、廁所、花圃、周圍；校園、其他大樓、運動場、綠地 |
| 光影與顏色 | `lighting3d.py`、`sunlight3d.py`、`outline3d.py`、`colors3d.py` | 燈光；窗外照進來的陽光；描邊；全遊戲的顏色 |
| 人物 | `looks3d.py`、`figure3d.py`、`motion3d.py`、`people3d.py`、`desks3d.py`、`sight3d.py` | 每個學生的長相；人形；走路、坐下等動作；NPC 面向哪裡；坐在座位上的人；只畫看得到的人 |
| 介面 | `screen2d.py`、`hud3d.py`、`colon3d.py`、`menu3d.py`、`intro3d.py`、`pictogram.py`、`failing3d.py`、`debug3d.py` | 畫在畫面上的 2D 圖形與文字；遊戲資訊與小地圖；便意的大腸；選單、成績單、排行榜；開頭照片、飛進教室、上課過場；廁所牌的小人圖示；失敗時的鏡頭；除錯顯示 |
| 聲音 | `sound3d.py` | 比較前後兩幀的遊戲狀態，找出要播的音效 |

測試檔大致和模組同名（例如 `stall_queue.py` 的測試在 `tests/test_stall_queue.py`），另有一些情境測試（例如 `test_hallway_jams.py`、`test_crowd_waiting.py`）。各模組的詳細說明見 [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md)。

## OOP 架構

遊戲規則全在 Python 模擬端，畫面（`frontend3d/`）只讀遊戲狀態、不寫回。以下列出類別怎麼分工，以及物件導向的四大特性和設計模式分別用在哪裡。各模組的詳細說明見 [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md)。

### 分層與組合

```mermaid
flowchart TD
    main["main.py"] --> SM["SceneManager<br/>（scenes.py，遊戲狀態機）"]
    main --> G3D["Game3D<br/>（frontend3d，只讀）"]
    G3D -. 每幀讀取 .-> SM
    SM --> Scene["StartScene／FloorScene<br/>（目前的場景）"]
    SM --> School["School<br/>（全校的廁所與 NPC）"]
    SM --> Urg["UrgencySystem（真便意）<br/>FeltUrgency（大腸顯示的便意）"]
    SM --> Rew["Rewards → Sneaking、Patience、Achievements"]
    SM --> Etc["StallEvents、Watch、Bumps、Defecation、<br/>CharacterSession、Attempt"]
    Scene --> Player["Player"]
    School --> RT["RestroomTraffic ×6<br/>（每間廁所的 NPC 交通）"]
    School --> Out["Outings（走出大樓的學生）"]
    RT --> SMgr["StallManager → Stall → StallDoor"]
    RT --> Lines["StallLines → StallQueue"]
    RT --> Parts["Arrivals、RestroomRoutes、LineWalking"]
    RT --> Outside["Outside（策略）<br/>EntranceOnly／FloorJourney"]
    RT --> Trip["NPCTrip（行程狀態機）"]
    Trip --> NPC["NPC"]
    Trip --> Walker["NPCWalker → RoutingWalker → FloorWalker"]
    NPC --> Beh["NPCBehavior（隔間裡的行為）"]
```

- **模擬與畫面分開**：遊戲規則的模組都不匯入 `frontend3d`，只有 `main.py` 匯入它。所以畫面能從 Pygame 俯視版換成 Panda3D 第一人稱，而不必改遊戲規則；自動測試和逐幀重播（`frontend3d/replay`）也能在沒有視窗的情況下跑。
- **組合優先於繼承**：`RestroomTraffic` 原本是一個大類別，後來拆成 `StallLines`（隊伍）、`Arrivals`（新 NPC 與出發時間）、`RestroomRoutes`（路線）、`LineWalking`（隊伍裡怎麼走）和 `Outside`（廁所外的走法），再組合起來（重構 RF-3b、RF-3c）。`SceneManager` 也是由便意、獎勵、隨機事件、撞人、被看到等物件組合而成。

### 四大特性

| 特性 | 在專案裡的例子 |
|---|---|
| 封裝 | `Stall` 的門、鎖、占用者只能透過 `knock()`、`push_door()`、`pull_door()`、`lock_door()`、`set_occupant()` 改變，每個動作回傳 `InteractionResult`（含 `ResultCode`），呼叫端不直接改內部狀態。`NPCTrip` 的狀態只能用 `enter(phase)` 改變，不合法的轉換會丟出 `InvalidTransition`。`NPC` 的剩餘使用時間（`_remaining_use_s`）、耐心等欄位是私有的，對外只提供唯讀 property |
| 繼承 | `NPC` → `MaleNPC`／`FemaleNPC` → 六種學生（見下方類別圖）；`NPCWalker` → `RoutingWalker`（被擋時用 A* 繞路）→ `FloorWalker`（大地圖上走教室與走廊）；`PlayScene` → `FloorScene`；`Scenario` → `Teleport` → 7 種傳送情境 |
| 多型 | `FeltUrgency` 對每個 `Distortion`（`Drift`、`Stall`、`CrampSurge`、`Held`、`FalseAlarm`、`Relief`、`ClassShift`）呼叫同樣的 `tick()`、`offset()`、`surge()`，再合成大腸顯示的便意。`Rewards` 對每個 `Reward` 呼叫 `tick()`。NPC 被敲門時呼叫目前行為的 `on_knock()`，一般使用與長時間占用各有回應。`SceneManager` 對目前的場景（`StartScene` 或 `FloorScene`）呼叫 `handle_event()`、`update()` |
| 抽象 | 用 `abc.ABC` 與 `@abstractmethod` 定義介面：`NPCBehavior`、`Distortion`、`Reward`、`Achievement`、`Outside`、`RestroomPick`、`WhenFull`、`Scenario`。呼叫端只依賴抽象類別，新增一種行為、一種成就或一種走法時不必改呼叫端 |

### 類別階層

NPC 用「性別 × 個性」的多重繼承：性別類別（`MaleNPC`、`FemaleNPC`）提供身體尺寸與性別，個性 mixin（`NormalPersonality` 等）只放個性相關的類別屬性（鎖門機率、插隊機率、會不會長時間占用、被敲門與被撞時說的話），兩者組合成六種學生。數字只寫在個性 mixin 一處，需要時男女的子類別仍可各自覆寫。

```mermaid
classDiagram
    class NPC {
        +LOCK_CHANCE
        +CUT_IN_CHANCE
        +SPECIAL_BEHAVIORS
        +on_knock()
        +on_door_opened()
        +decides_to_lock()
        +decides_to_cut_in()
    }
    NPC <|-- MaleNPC
    NPC <|-- FemaleNPC
    MaleNPC <|-- MaleNormalStudent
    MaleNPC <|-- MaleDelinquentStudent
    MaleNPC <|-- MaleLonerStudent
    FemaleNPC <|-- FemaleNormalStudent
    FemaleNPC <|-- FemaleDelinquentStudent
    FemaleNPC <|-- FemaleLonerStudent
    NormalPersonality <|-- MaleNormalStudent
    NormalPersonality <|-- FemaleNormalStudent
    DelinquentPersonality <|-- MaleDelinquentStudent
    DelinquentPersonality <|-- FemaleDelinquentStudent
    LonerPersonality <|-- MaleLonerStudent
    LonerPersonality <|-- FemaleLonerStudent
    NPC o-- NPCBehavior : 目前的行為
    NPCBehavior <|-- NormalUseBehavior
    NPCBehavior <|-- LongUseBehavior
```

其他的抽象類別與子類別：

| 抽象類別（檔案） | 子類別 | 用途 |
|---|---|---|
| `NPCBehavior`（`behavior.py`） | `NormalUseBehavior`、`LongUseBehavior` | NPC 在隔間裡做什麼、用多久、被敲門與被推門時的反應 |
| `Distortion`（`felt_urgency.py`） | `Drift`、`Stall`、`CrampSurge`、`Held`、`FalseAlarm`、`Relief`、`ClassShift` | 大腸顯示的便意偏離真實便意的各種方式：緩慢起伏、卡住、絞痛、撞到暴衝、假警報、獎勵、上課後的變化 |
| `Reward`（`rewards.py`） | `Sneaking`、`Patience`、`Achievements` | 減便意的獎勵 |
| `Achievement`（`achievements.py`） | `Reach`、`AllRestrooms`、`Survive`、`CalmBreak`、`StillThroughCramp`、`Knocks`、`For`、`Tackles`、`CloggedTwice`、`BackFromTheBrink`、`MetAgain` | 21 個成就。同一種條件用參數重用，例如 `Reach("頂樓的風", …)`、`For("控分狂魔", …)` |
| `Outside`（`restroom_outside.py`） | `EntranceOnly`、`FloorJourney` | NPC 在廁所外怎麼走：單獨一間廁所只走到入口；大地圖從教室座位出發，可能走樓梯去別層 |
| `RestroomPick`（`restroom_choice.py`） | `OwnFloor`、`Nearest` | 出發時選哪一層的廁所 |
| `WhenFull`（`restroom_choice.py`） | `CutIn`、`GoBackToClass`、`WaitInLine`、`TryAnotherFloor` | 看到廁所很滿時怎麼辦 |
| `Scenario`（`debug_scenarios.py`） | `Cramp`、`FalseAlarm`、`Bump`、`TrueUrgency`、`OutOfTheAnus`、`BellSoon`、`Teleport`（再細分 7 種傳送） | 開發工具的測試情境 |

畫面端（`frontend3d/`）也有自己的階層，例如 `Layer` → `HudView`、`MapView`、`MenuView`、`IntroView`、`DebugView`（畫在畫面上的各層 2D 介面），`DoorView` → `StallDoorView`。

### 設計模式

| 模式 | 在哪裡 | 說明 |
|---|---|---|
| State（狀態機） | `npc_trip.py` 的 `TripPhase`、`TRANSITIONS`、`NPCTrip`；`scenes.py` 的 `GameState` | NPC 行程的每個階段（去廁所、排隊、走向隔間、推門、使用、離開……）與允許的轉換集中在一張表，狀態圖見 [docs/diagrams/npc_trip_states.md](docs/diagrams/npc_trip_states.md)。遊戲本身是封面 → 選角色 → 載入 → 遊玩／暫停 → 上課 → 結算的狀態機 |
| Strategy（策略） | `Outside`、`RestroomPick`、`WhenFull`、`NPCBehavior`、`Achievement`、`Scenario` | 可替換的演算法物件。例如 `RestroomTraffic` 不知道自己在大地圖還是單獨一間廁所，只呼叫 `Outside` 的方法 |
| Composite（組合） | `Achievements` | 它本身是一個 `Reward`，裡面裝了 21 個 `Achievement`；`Rewards` 把它和其他獎勵一視同仁 |
| Mixin | `NormalPersonality`、`DelinquentPersonality`、`LonerPersonality` | 個性與性別兩個維度各自獨立，組合出六種學生，不必寫六份重複的程式 |
| Template Method | `Scenario.apply()` → 子類別的 `_apply()`；`NPC.on_knock()` | 共同的流程寫在父類別（檢查是否正在遊戲中；先問目前的行為，再套個性的台詞），變化的部分由子類別或組合的物件提供 |
| Parameter Object／依賴注入 | `UrgencySettings`、`FeltSettings`、`TrafficSettings`、`TroubleSettings`、`ChoiceSettings`（frozen dataclass） | 數值集中在設定物件，建構時注入，例如 `FeltUrgency(rng, settings)`。測試可以換一組設定而不改程式；平衡調整（G4-10、G4-11）幾乎只改這些值 |
| Facade | `SceneManager`、`School` | 畫面和場景只透過它們存取遊戲，例如 `School.traffic_at(location)`、`School.npcs_at(location)`，不必知道內部有幾間廁所、幾個交通物件 |
| Value Object | `InteractionResult`、`NPCReaction`、`Moment`、`Reading`、`Earned` | 不可變的小物件，用來在物件之間傳遞結果與當下的狀態 |

### 可測試性

- 約 1,100 個測試函式（參數化後約 1,500 個測試），分布在 `tests/` 與 `frontend3d/tests/`。
- 亂數都有種子。新的隨機性（例如敲門時說哪句話、馬桶阻塞）用以 NPC 編號等為種子的獨立 `Random`，不打亂原本的抽取順序，所以同一個種子每次的結果都一樣。
- 新功能的測試會用 monkeypatch 把功能關掉，確認測試真的會失敗，證明有測到改動。
- 逐幀重播（`frontend3d/replay`）照固定的操作腳本跑，把每一幀的遊戲狀態算成一個 digest。重構後 digest 不變，就證明行為沒變。

### 建議的閱讀順序

1. [scenes.py](scenes.py) 的 `SceneManager`：一局的流程與遊戲狀態機。
2. [npc.py](npc.py)、[behavior.py](behavior.py)：NPC 的類別階層與隔間裡的行為。
3. [npc_trip.py](npc_trip.py)、[restroom_traffic.py](restroom_traffic.py)：NPC 行程狀態機，以及廁所交通的組合。
4. [stall.py](stall.py)、[stall_queue.py](stall_queue.py)：隔間與隊伍的封裝。
5. [felt_urgency.py](felt_urgency.py)、[rewards.py](rewards.py)、[achievements.py](achievements.py)：抽象類別與多型。
6. [restroom_choice.py](restroom_choice.py)、[restroom_outside.py](restroom_outside.py)：策略模式。

## 技術特點

下面的數據都記在 [docs/CHANGELOG.md](docs/CHANGELOG.md) 對應的版本裡（括號內是版本編號）。

### 換引擎：用數據決定，只換畫面

一開始是 Pygame 俯視版，後來先試了 Pygame 自己畫的第一人稱，最後改成 Panda3D（T1、T2）。決定前，兩種方案用同樣的路線各量了 36 次：走樓梯時每幀的 p95，Pygame（320×180）是 20.0 ms，達不到 60 fps；Panda3D（1280×720，燈光全開）是 6.6 ms。Pygame 每加一種立體物件，就得多寫排序和遮擋的特例；Panda3D 的深度緩衝會自己處理。

因為遊戲規則和畫面一開始就分開，換引擎時只重寫畫面、視窗和輸入。NPC、排隊、便意的程式都沒動，逐幀重播的結果也和換之前一樣。三個時期的版本都留在 git tag（`milestone-topdown`、`milestone-pseudo3d`、`milestone-panda3d`），見 [docs/DEVELOPMENT_HISTORY.md](docs/DEVELOPMENT_HISTORY.md)。

### 解決卡頓

全校同時有上百個 NPC，校園上還有其他大樓的學生。為了不卡頓，用了以下幾種做法：

- **只畫看得到的人**（M4-3，`frontend3d/sight3d.py`）：用鏡頭視錐、牆和樓板判斷每個人看不看得到，看不到的只算位置和規則，不畫。為了確認沒有畫漏，隨機取 960 個視角，比對「只畫看得到的」和「全部都畫」，960 張逐像素都相同。
- **看不到的就算得粗**（M5-4，`campus_sight.py`）：校園上玩家看不到的人不互撞，閒晃的人原地站著。玩家不在的樓層，走廊上的 NPC 不預判、不繞路，被擋 1 秒就直接穿過；樓梯附近仍照完整規則，以免人疊在一起帶到玩家那層。算力都留給玩家看得到的地方。
- **A\* 加速，結果完全相同**：搜尋一次約 25 → 9 ms，開局第一步 302 → 12 ms（M4-3）。目標根本到不了時，先從目標反向做一次放寬條件的 flood fill，3,000 格內碰不到起點就直接判定沒路，不必搜遍整個房間：最慢的一次 530 → 8 ms（R1d-3c-1.1）。全校每幀最多做 2 次 A\*（`SearchBudget`），輪不到的 NPC 下一幀再找，避免很多人同時被擋時，同一幀擠進一堆搜尋。
- **人物模型分批預先建好**（M5-4e、M5-4f）：一個人形約有 40 個建造步驟。原本學生離開座位時要整個重做，一幀內做完又觸發垃圾回收，造成尖峰。改成每個學生的人形整局只做一次；還沒出現的人由 `_make_ahead` 每幀用約 2 ms 的配額慢慢做；開局後呼叫 `gc.freeze()`。最慢 5% 的幀從 55.2 降到 35.7 ms。
- **背景載入**（G1.1、B7）：整棟大樓和校園的建造寫成 generator，每建一小塊就 `yield`，每幀只建約 12 ms，在封面和開頭照片播放時偷偷建好。另開執行緒建造的方式試過：Panda3D 有視窗時會 segfault，所以改用 generator。換局時建築只拿下、不重建，第二局載入時接手那一幀從 11 秒降到約 0.27 秒。
- 整體成效（M4-3，Windows，同時約 64 人）：每幀中位數 8.5～9.1 → 6.3～6.8 ms；超過 33 ms 的幀 34～42 → 2。

### A\* 尋路：動線優先，被擋才繞

NPC 平常沿著設計好的動線走（例如廁所裡「從入口右半邊進、沿底部走到隊伍、用完從左半邊出去」）。只有被擋住超過一小段時間（被擋 0.5 秒，或擋路的人已經站著 1 秒以上），或原本的路走不通時，才用 A\* 找另一條路，繞過去之後再接回原來的動線（R1d-3c，`walk_grid.py`、`routing_walker.py`、`queue_space.py`）。這樣多數時候 NPC 的走法可預測、可重現，A\* 只是被堵住時的替代方案。

- **格子與障礙**：4 px 一格。牆和設施只算一次；人、門板和成本每次搜尋時才疊上去。站著的人、玩家、門板範圍和使用中的隔間視為封閉；走動中的人只提高成本（×5），因為他們很快會走開。
- **身體有方向**：人的身體是長方形（肩寬大於厚度）。搜尋的狀態是「格子 + 身體直放或橫放」：往 x 方向走身體要橫放放得下，往 y 方向走要直放放得下，只在兩種都放得下的地方轉身。所以找到的路一定照得著走，不會叫 NPC 側著身子穿過放不下的縫。
- **不穿過隊伍**：`QueueSpace` 收集每條隊伍占用的空間（隔間門前到隊尾那人身後、一個肩寬寬），走進去的成本 ×17，大約等於多繞 4 m。所以 NPC 寧可繞遠路，也不會從排隊的人中間穿過；真的沒有別條路時才穿過，這也符合現實。
- **拉直與不穿牆**：格子路徑會拉直成少數幾個轉折點，拉直時用身體實際的矩形和 Liang–Barsky 線段裁剪精確檢查，不會切過牆角。NPC 這一步如果會讓身體進到牆裡，就收回這一步，改用 A\* 找路，所以絕不穿牆。
- **找不到路就等**：等 1 秒再試，不會硬擠。
- 成效（V5 廁所，8 個種子 × 200 秒，改動前 → 改動後）：玩家站在進來的走道上時，NPC 卡超過 5 秒 33 → 0 次，回到教室的人 57 → 102；身體進到牆或設施裡的幀數 1232 → 0。

### NPC 互相卡住

人多的地方，NPC 之間很容易卡死。從簡單到最後手段，依序處理：

1. **前瞻繞行**：NPC 看前方約三個身位，提早繞開擋路的人；迎面相遇時雙方都靠右；對方不動或比較慢時，選有空間的那一側。
2. **讓路**：兩人在窄處正面卡住時，回教室的人讓要出去的人，其他情況依編號決定誰退到旁邊。
3. **原地等待**（M5-3）：前方約 2 m 內人很多，或擋路的人自己也被擋住時，就停下來等（現實也是這樣），不做 A\*。前面空了以後，每個人隨機等 0.2～0.6 秒再走，免得一群人同時起步又撞在一起。
4. **A\* 繞路**：見上一節。
5. **穿過保險**：被其他 NPC 擋住、1.5 秒都沒有更接近目標，才暫時穿過對方。這是最後手段，永遠不穿過玩家；如果擋路的人是被玩家擋住，就乖乖等。

每次改 NPC 行為都要附數據：用同一個腳本、同樣的種子和玩家位置，在暫時的 `git worktree` 裡跑改動前的版本，和新版比較「重疊幀數、穿過次數、卡超過 5 秒的次數、回到教室的人數」。目標是讓穿過保險幾乎用不到。

### 重構：只改結構，證明行為沒變

功能越加越多，幾個核心類別也越來越大，所以做了一系列重構（RF-1～RF-4）。原則是只改結構、不改行為。行為沒變的證明有三項：

- 完整 pytest 通過，測試只改呼叫方式，不改斷言；
- 兩條逐幀重播的 digest 不變；
- 亂數的抽取順序不動。

| 階段 | 做了什麼 | 結果 |
|---|---|---|
| RF-2 | 俯視版退役，只留 Panda3D 大地圖；刪掉 Pygame 繪圖、舊的過場和舊廁所的走法。退役前打 tag `before-rf2` | 刪掉只測舊畫面、舊廁所的測試，1423 → 1200 個 |
| RF-3a | 舊廁所 V0 的走法約 600 行刪除，`TailJoinTraffic` 併回 `RestroomTraffic` | 兩檔 2336 → 1535 行；測試 1200 → 1126 個 |
| RF-3b | `RestroomTraffic` 用組合拆成 `RestroomRoutes`（路線）、`StallLines`（隊伍）、`LineWalking`（隊伍裡怎麼走）、`Arrivals`（新 NPC） | 1535 → 889 行 |
| RF-3c | 原本用繼承區分「單獨一間廁所」和「大地圖」（`FloorTraffic(RestroomTraffic)`），改成持有策略物件 `Outside`（`EntranceOnly`／`FloorJourney`），`RestroomTraffic` 不再被繼承 | 最後 893 行，另外 6 個各 100～430 行的類別 |
| RF-4 | 從 `SceneManager` 拆出 `School`（全校的廁所與 NPC）、`Bumps`（撞人冷卻），場景搬到 `floor_scene.py`，維持單向匯入 | `scenes.py` 1091 → 512 行 |

RF-3b 拆分時討論過用 mixin 還是組合，最後選組合（has-a）：每個組件的依賴在建構時傳入，每幀的碰撞快照當參數傳，組件之間不互相讀寫，可以單獨測試，也可以單獨替換。

## 與企劃書的差異

原企劃見 [PROJECT_PROPOSAL.md](PROJECT_PROPOSAL.md)：預計 4 週，2D 俯視像素風，MVP 是一層樓、一間廁所、三個隔間。實際上 MVP 在第一階段（俯視版）就完成了，之後的時間都用在第一人稱、全校的 NPC 和遊戲性上。

| 企劃 | 實作 | 為什麼 |
|---|---|---|
| 2D 俯視像素風 | Panda3D 第一人稱，三層樓加校園 | 第一人稱才有「不知道隔間裡有沒有人」的緊張感；假 3D 在樓梯達不到 60 fps |
| 一條便意條，80% 警告 | 大腸 + 假便意，真實便意藏起來 | 玩家不能只靠數字計算，要判斷身體的訊號 |
| 便意滿就失敗 | 另外加上被當成變態、鐘響時還在異性廁所、史萊姆掉出肛門超過 3 秒 | 異性廁所成為高風險的捷徑 |
| 走到隔間按 E 過關 | 關門、坐下、連按用力拉完 | 過關前的最後一段也有壓力（沒鎖門可能被推開） |
| 隊伍由 `QueueManager` 管理（企劃本來就是每間隔間各自排隊，由玩家決定排哪一間） | 每間隔間一個 `StallQueue`，由 `StallLines` 管理；玩家站進地上的白圈才算排隊 | 每條隊伍跟著自己的隔間，隊伍的位置畫在地上，規則看得見，玩家和 NPC 判斷一致 |
| NPC 的 FSM（`NPCBehavior`） | 行程狀態機（`npc_trip.py` 的 `TripPhase`、`TRANSITIONS`）；`NPCBehavior` 改成隔間裡的行為 | 概念相同，狀態更多（推門、換層、出教學大樓） |
| A\* 全程尋路（`AStarPathfinder`） | 固定動線 + 前瞻繞行，只在廁所裡被擋時用 A\* | 可預測、可重現、好測試 |
| `ObservationSystem`、`RestroomMemory` | NPC 只依看得到的資訊判斷（門開著、有人排隊、推門結果）；`RestroomMemory` 記得看過哪間很滿，過期作廢 | 一樣是非全知，結構較簡單 |
| 選廁所的 Strategy Pattern（`NearestStrategy`、`ExpectedWaitStrategy`、`ImpatientStrategy`） | 出發時用 `RestroomPick`（`OwnFloor`、`Nearest`）；看到很滿時用 `WhenFull`（`CutIn`、`GoBackToClass`、`WaitInLine`、`TryAnotherFloor`），比較「在這裡等」與「去別層再等」的時間；每人以動機值和閾值決定 | 出發和看到很滿是兩個獨立的決定；每人用自己的種子，不影響遊戲的亂數 |
| 換目標的冷卻時間 | 一節下課最多換 3 次廁所 | 避免在兩間廁所之間來回跑 |
| 事件：故障、清潔中、驅離（`EventManager`、`GameEvent`） | 馬桶阻塞、故障、長時間占用（`StallEvents`）；進異性廁所被看到就失敗 | 台灣高中生自己掃廁所，沒有清潔中；抽菸、吃東西從外面看不出來，合併成長時間占用 |
| 多樓層是「有餘力再做」 | 三層樓、樓梯、頂樓、校園都做了 | 換引擎後效能足夠 |
| `Game`、`ExplorationScene`、`InteractionController` | `SceneManager` 負責遊戲狀態機；`FloorScene` 處理玩家互動；`School` 管全校的廁所與 NPC | 隨大地圖重新分工 |
| 沒有提到 | 成就、排行榜、劇情照片、音效、成績單、開發工具的測試情境 | 完整的遊戲流程 |

企劃中還沒做的：

- **C 模式**（廁所或 NPC 的專屬互動畫面）。
- **NPC 等太久就換隊**（企劃的 `ImpatientStrategy`）。設計已經定好（換隊陷阱、前後包夾），見 [docs/QUEUE_SWITCHING_07D3.md](docs/QUEUE_SWITCHING_07D3.md)。目前只做了它的基礎，也就是白圈排隊、補位規則與 3 秒寬限。
- **小便斗與洗手台的使用**：廁所裡有這些設施，NPC 還不會用。

逐項的類別對應見 [docs/PROPOSAL_VS_IMPLEMENTATION.md](docs/PROPOSAL_VS_IMPLEMENTATION.md)。

## 開發者資訊

### 開發用的啟動選項

```bash
python main.py --map               # 跳過開始畫面：男生直接坐在 2F 3 班座位
python main.py --map female        # 女生，從 2F 4 班座位出發
python main.py --debug             # 開啟開發工具
python main.py --seed 3            # 固定亂數種子：每次的 NPC 都一樣
python main.py --speed 4           # 從 4 倍速開始（1、2、4、8，會自動開啟開發工具）
python main.py --help              # 列出所有選項
```

開發工具開啟時，遊戲固定以 1/60 秒為一幀計算（與自動測試相同），快轉就是每畫一次連算好幾幀；電腦跟不上時會變慢，不會跳幀。

### 開發工具的按鍵

加 `--debug`（或 `--speed`）才有作用；暫停時仍可轉視角。

| 按鍵 | 功能 |
|---|---|
| 1 | 除錯顯示開／關（右上角是真實便意與下課時鐘） |
| 2／3 | 暫停或繼續／暫停時前進一幀 |
| 4／5 | 變慢／變快（1、2、4、8 倍） |
| 6 | 凍結或恢復便意 |
| 7／8 | 開關陰影／開關逐像素光照 |
| 9 | 截圖（存到 `frontend3d_shots/`） |

測試情境（字母鍵，`debug_scenarios.py`）：

| 按鍵 | 情境 | 按鍵 | 情境 |
|---|---|---|---|
| C | 絞痛（先預兆） | T | 傳送到自己廁所的空隔間 |
| V | 假警報（有預兆） | X | 傳送到異性廁所入口 |
| B | 撞到暴衝 | Y | 異性廁所的空隔間，下課剩 25 秒 |
| U | 真實便意調高 | Q | 傳送到最長隊伍的隊尾 |
| O | 史萊姆掉出肛門 | G | 兩間馬桶阻塞 |
| N | 下課剩 15 秒 | H | 傳送到頂樓 |
| | | J | 傳送到校園跑道 |

除錯顯示：左下角是時間、種子、位置、重疊與穿過次數、每幀時間；NPC 頭上是編號、狀態和被誰擋了幾秒；小地圖放大，顯示所有 NPC、路線與隊伍位置。

### 測試

```bash
python -m pytest -q -n auto --dist worksteal
```

用 pytest-xdist 平行執行，全套約 4 分鐘（16 核心）；只跑少數測試時可以不加 `-n`。3D 版的測試在 `frontend3d/tests`。

### README 截圖

```bash
python tools/readme_shots.py              # 重拍 docs/screenshots/ 的 9 張（要跑幾分鐘，會開一個遊戲視窗）
python tools/readme_shots.py --only line  # 只重拍其中幾張
```

### 文件

| 文件 | 內容 |
|---|---|
| [CLAUDE.md](CLAUDE.md) | 開發規則、常用指令、模組一覽 |
| [NOTES.md](NOTES.md) | 目前進度、待辦、已知問題 |
| [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) | 每個模組的詳細說明 |
| [docs/CHANGELOG.md](docs/CHANGELOG.md) | 每個版本改了什麼 |
| [docs/DESIGN_DECISIONS.md](docs/DESIGN_DECISIONS.md) | 已定案的設計決策 |
| [docs/DEVELOPMENT_HISTORY.md](docs/DEVELOPMENT_HISTORY.md) | 開發歷程 |
| [docs/diagrams/npc_trip_states.md](docs/diagrams/npc_trip_states.md) | NPC 行程狀態圖 |
| [tools/probes/](tools/probes/) | NPC 行為探查腳本 |

### 使用的技術

- Python 3.12
- Pygame 2.6（遊戲模擬、輸入事件）、Panda3D 1.10（第一人稱畫面）
- pytest、pytest-xdist
- Visual Studio Code、Git／GitHub

### 素材

- 字型：Noto Sans TC（SIL Open Font License，見 `assets/fonts/OFL.txt`）
- 音效：Kenney、Freesound（CC0）與 myinstants，來源見 `assets/sounds/CREDITS.md`

## Course

AOOP Final Project
