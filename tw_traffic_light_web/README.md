
# 台股紅綠燈波段提醒網頁版

這是一個可以在 iPhone、電腦瀏覽器開啟的台股紅綠燈投資提醒儀表板。

## 功能

- 自動抓台股日線資料
- 計算 5 / 20 / 60 日均線
- 判斷成交量與 K 線
- 依照 SOP 顯示紅綠燈：
  - 🟢 綠燈：買進 / 加碼
  - 🟡 黃燈：觀望 / 續抱
  - 🔴 紅燈：賣出 / 減碼 / 停損
- 可在側邊欄修改持股與成本

## 安裝

```bash
pip install -r requirements.txt
```

## 執行

```bash
streamlit run app.py
```

打開後網址通常是：

```text
http://localhost:8501
```

## iPhone 使用方式

### 方式一：同一個 Wi-Fi 區域網路使用

在電腦執行：

```bash
streamlit run app.py --server.address 0.0.0.0
```

查詢電腦的區域網路 IP，例如：

```text
192.168.1.10
```

iPhone Safari 開啟：

```text
http://192.168.1.10:8501
```

### 方式二：加入主畫面

iPhone Safari 開啟網頁後：

1. 點分享按鈕
2. 選「加入主畫面」
3. 命名為「台股紅綠燈」
4. 之後就會像 App 一樣出現在主畫面

## 部署到網路

可以部署到：

- Streamlit Community Cloud
- Render
- Railway
- 自己的雲端主機

部署後 iPhone 就能隨時開啟，不用同一個 Wi-Fi。

## 修改持股

可直接在網頁左側修改，也可改 `config.json`。

範例：

```json
{
  "name": "元太",
  "ticker": "8069.TWO",
  "shares": 500,
  "cost": 196.0
}
```

## 注意

- yfinance 台股資料可能延遲，不適合當沖。
- 建議每日收盤後使用。
- 本工具不是投資建議，只是 SOP 自動化。
