![hsr_ticket 首圖](docs/cheat-sheet-banner.svg)

# hsr_ticket

> **English summary.** A helper for booking Taiwan High Speed Rail tickets on Windows. You choose the stations, the date, the earliest departure time and the number of tickets in a window. The tool then opens the booking page in your default browser and shows a cheat sheet that stays on top: it lists what to choose and has one-click copy buttons for your ID number, phone and email. It does not control the browser, so picking the train, typing the verification code and paying are done by you. The release has a standalone exe built by GitHub Actions, and the unit tests run on every push.

高鐵訂票小幫手：在視窗選好車站、日期、時間，程式用你平常的瀏覽器打開高鐵訂票網頁，並在旁邊放一張小抄，上面寫著要選什麼，還有一鍵複製身分證字號、手機、Email 的按鈕。

> 程式只開網頁和顯示小抄，不控制瀏覽器。選車站、輸入驗證碼、挑車次、按「完成訂位」、付款都由你本人做。

## 它做了什麼

![四個步驟](docs/steps.svg)

| 步驟 | 誰做 | 說明 |
| :-: | --- | --- |
| 1 | 你 | 在視窗選出發站、抵達站、日期、最早出發時間、張數，填訂票人資料，按「開始」。 |
| 2 | 程式 | 用這台電腦的預設瀏覽器打開高鐵訂票網頁，並在螢幕右邊顯示小抄。小抄會一直在最上面。 |
| 3 | 你 | 照小抄在網頁上選車站、日期、時間、張數，輸入驗證碼，按「開始查詢」。 |
| 4 | 你 | 選車次，按「確認車次」。 |
| 5 | 你 | 在小抄上按「複製」，到網頁的欄位按一下，按 Ctrl + V 貼上。身分證字號、手機、Email 各做一次。 |
| 6 | 你 | 檢查車次和票價，選會員選項，勾同意，按「完成訂位」，再依高鐵的期限付款。 |

### 小抄長這樣

![訂票小抄](docs/cheat_sheet.png)

### 為什麼不讓程式自己填

原本的做法是讓程式開一個 Chrome 把表單填好。2026-12-02 實測，高鐵網站不回應這種由程式開出來的 Chrome 送出的查詢：按下「開始查詢」之後頁面一直轉，等了 5 分鐘都沒有結果；故意送一個錯的驗證碼，網站一樣不回應。

用你平常的瀏覽器就沒有這個問題，所以改成現在的做法。程式不會用隱藏自動化特徵之類的方式去繞過網站的這個機制。

## 給家人用：下載 exe（Windows）

![下載與使用](docs/get-started.svg)

不用裝 Python。電腦上要有 Google Chrome。

1. 到 [Releases](../../releases/latest) 頁面下載 `hsr_ticket.exe`，放進一個自己的資料夾，例如桌面上的 `hsr`。
2. 按兩下。第一次會跳出藍色的「Windows 已保護您的電腦」，按「其他資訊」→「仍要執行」。這是因為 exe 沒有付費的數位簽章。
3. 在視窗選班次、填訂票人資料，按「開始」。
4. 瀏覽器會打開高鐵訂票網頁，照螢幕右邊的小抄一步一步做。

### 視窗長這樣

![設定視窗](docs/window.png)

| 欄位 | 可以選什麼 |
| --- | --- |
| 出發站、抵達站 | 高鐵 12 個車站。 |
| 日期 | 今天起 28 天內，清單上有星期幾。預設是離今天最近的、上次選的那個星期幾。 |
| 最早出發 | 高鐵網站提供的時間，每半小時一格。 |
| 全票張數 | 1 到 10 張。其他票種（孩童、敬老、愛心、大學生）自己在網頁上選。 |
| 身分證字號、手機、Email | 可以留空，到時候自己在網頁上輸入。有填的話小抄上會有「複製」按鈕。格式打錯會提醒。 |

- 選的班次存在 exe 旁邊的 `settings.ini`，訂票人資料存在 `.env/passenger.ini`，下次打開就是上次填的。
- 訂票人資料只存在這台電腦，不會傳到別的地方，只顯示在小抄上。紀錄檔裡不會出現這些資料。
- 訂好之後按小抄上的「訂好了，關閉小抄」，黑色視窗也會跟著關掉。

## 用 Python 執行

```bash
# Install Selenium
pip install -r requirements.txt
```

```powershell
# Choose the trip in the window, then open the booking page with the cheat sheet
python book_hsr.py --setup

# No window: open the booking page and print what to choose (uses settings.ini)
python book_hsr.py

# A given date
python book_hsr.py 2026/12/19 --setup
```

Selenium 只有下面的 `--auto` 會真的用到，但程式一啟動就會載入它，所以還是要先裝。

### 讓程式自己填（`--auto`，目前網站不回應）

```powershell
# Drive a Chrome window and fill the pages in
python book_hsr.py --setup --auto
```

程式會開一個 Chrome，把車站、日期、時間、張數填好，等你輸入驗證碼並按「開始查詢」，接著挑車次、按「確認車次」、填取票人資料，停在「完成訂位」之前。網站 45 秒內沒有回應就會停下來並說明原因，不會一直卡著。

這個做法保留下來，是因為網站的行為可能會變。它不是預設值，原因見上面「為什麼不讓程式自己填」。

## 發布新版 exe

推一個 `v` 開頭的 tag，GitHub Actions（`.github/workflows/build-exe.yml`）就會在 Windows 上用 PyInstaller 打包，並把 `hsr_ticket.exe` 和它的 SHA-256 檢查碼掛到同名的 Release。

```bash
# Publish a new exe
git tag v1.0.1
git push origin v1.0.1
```

## 預設的條件

都在 `book_hsr.py` 開頭，有 `settings.ini` 時以它為準：

| 項目 | 預設值 | 程式裡的寫法 |
| --- | --- | --- |
| 出發站 | 南港 | `START_STATION = "南港"` |
| 抵達站 | 桃園 | `END_STATION = "桃園"` |
| 星期幾 | 週六 | `RIDE_WEEKDAY = 5` |
| 最早出發時間 | 09:00 | `DEPARTURE_TIME = "09:00"` |
| 全票張數 | 1 | `TICKETS = 1` |
| 可訂天數 | 今天和之後 28 天 | `BOOKING_DAYS_AHEAD = 28` |

## 現況與已知限制

記錄日期：2026-12-02

已經實際跑過、確認可以的：

- 設定視窗和小抄的外觀；兩個視窗的高度在 768 像素高的螢幕上放得下。
- 打包成 exe 之後按兩下會跳出設定視窗。
- 車站、時間清單和「可訂 28 天」是當天從高鐵訂票頁讀到的。
- `--auto`：打開訂票頁、關掉 cookie 提示、選車站、填日期時間張數，停在驗證碼等人輸入。
- `--auto` 送出查詢之後網站不回應（使用者實際輸入驗證碼試過一次，另外用錯的驗證碼試過一次）。

- 用 exe 加小抄在平常的瀏覽器上把整個流程走過一次，使用者回報正常（2026-12-02）。

還沒有實際跑過的：

- `--auto` 在驗證碼之後的步驟（挑車次、填取票人資訊），因為網站不回應，走不到。

已知限制：

- 小抄只列單程、全票的選項。來回票、其他票種、指定車次、早鳥優惠自己在網頁上選。
- 小抄是照你在視窗裡選的內容顯示的，它不知道網頁上實際選了什麼，送出前請自己再看一次。

## 測試

```bash
# Run the tests (no browser needed)
python -m unittest discover -s tests -v
```

涵蓋不需要瀏覽器的部分：可訂的日期、設定檔與訂票人資料的讀寫和檢查、開網頁、紀錄檔不會寫出個資、`--auto` 挑哪一班車。每次推到 `main` 或開 PR，GitHub Actions 會自動跑。

## 檔案

```text
.
├── README.md
├── book_hsr.py                 主程式
├── settings_window.py          設定視窗和小抄
├── requirements.txt
├── requirements-build.txt      打包 exe 才需要的套件
├── LICENSE
├── SECURITY.md
├── .gitignore
├── .github
│   ├── dependabot.yml          有新版套件時自動開 PR
│   └── workflows
│       ├── build-exe.yml       打包 exe
│       └── tests.yml           自動測試
├── docs
│   ├── cheat-sheet-banner.svg
│   ├── steps.svg
│   ├── get-started.svg
│   ├── window.png
│   └── cheat_sheet.png
└── tests
    └── test_book_hsr.py
```

只存在你的電腦上、不進 git 的檔案：

```text
.
├── settings.ini            視窗裡選的班次
├── .env
│   └── passenger.ini       身分證字號、手機、Email
└── logs
    └── book_hsr.log        每次執行的紀錄
```
