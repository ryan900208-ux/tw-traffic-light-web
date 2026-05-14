
"""
台股紅綠燈波段提醒網頁版
- Streamlit Web App
- 自動抓取台股日線資料
- 用紅綠燈呈現：買進 / 觀望 / 賣出或減碼
"""

from __future__ import annotations

import json
import math
from datetime import datetime
from pathlib import Path
from typing import Dict, Any, List, Optional, Tuple

import pandas as pd
import streamlit as st
import yfinance as yf


CONFIG_PATH = Path("config.json")


# ---------- 基礎資料 ----------

def load_config() -> Dict[str, Any]:
    if CONFIG_PATH.exists():
        return json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
    return {
        "total_assets": 200000,
        "cash": 20000,
        "positions": [
            {"name": "元太", "ticker": "8069.TWO", "shares": 500, "cost": 196.0, "role": "彩色電子紙成長股"},
            {"name": "東元", "ticker": "1504.TW", "shares": 0, "cost": None, "role": "AI資料中心電力 / 重電"},
            {"name": "英業達", "ticker": "2356.TW", "shares": 0, "cost": None, "role": "AI伺服器"},
            {"name": "中信金", "ticker": "2891.TW", "shares": 0, "cost": None, "role": "金融防守股"},
        ],
    }


def save_config(config: Dict[str, Any]) -> None:
    CONFIG_PATH.write_text(json.dumps(config, ensure_ascii=False, indent=2), encoding="utf-8")


@st.cache_data(ttl=900)
def fetch_ohlcv(ticker: str, period: str = "6mo") -> pd.DataFrame:
    df = yf.download(ticker, period=period, interval="1d", auto_adjust=False, progress=False)
    if df.empty:
        raise ValueError(f"抓不到 {ticker} 的資料")

    if isinstance(df.columns, pd.MultiIndex):
        df.columns = [c[0] for c in df.columns]

    df = df.dropna(subset=["Open", "High", "Low", "Close", "Volume"]).copy()
    df["MA5"] = df["Close"].rolling(5).mean()
    df["MA20"] = df["Close"].rolling(20).mean()
    df["MA60"] = df["Close"].rolling(60).mean()
    df["VOL20"] = df["Volume"].rolling(20).mean()
    return df


def pct_change_today(df: pd.DataFrame) -> float:
    if len(df) < 2:
        return 0.0
    prev = float(df["Close"].iloc[-2])
    cur = float(df["Close"].iloc[-1])
    return 0.0 if prev == 0 else (cur / prev - 1) * 100


def volume_state(row: pd.Series) -> str:
    vol = float(row["Volume"])
    vol20 = float(row.get("VOL20", math.nan))
    if math.isnan(vol20) or vol20 <= 0:
        return "量能不足"
    ratio = vol / vol20
    if ratio >= 1.8:
        return "爆量"
    if ratio >= 1.2:
        return "放量"
    if ratio <= 0.8:
        return "量縮"
    return "量能正常"


def kbar_state(row: pd.Series) -> str:
    o = float(row["Open"])
    h = float(row["High"])
    l = float(row["Low"])
    c = float(row["Close"])
    total = max(h - l, 1e-9)
    body = abs(c - o)
    upper = h - max(o, c)
    lower = min(o, c) - l

    if c > o and body / total >= 0.55:
        return "長紅K"
    if c < o and body / total >= 0.55:
        return "長黑K"
    if upper / total >= 0.45:
        return "長上影線"
    if lower / total >= 0.45:
        return "長下影線"
    return "一般K"


def tech_status(row: pd.Series) -> Tuple[str, str]:
    close = float(row["Close"])
    ma20 = float(row["MA20"])
    ma60 = float(row["MA60"])

    if math.isnan(ma20) or math.isnan(ma60):
        return "資料不足", "均線資料不足"

    if close > ma20 and close > ma60:
        return "偏多", "站上月線與季線"
    if close < ma20 and close > ma60:
        return "震盪", "跌破月線但仍守季線"
    if close < ma60:
        return "轉弱", "跌破季線"
    return "震盪", "均線交錯"


def days_above(df: pd.DataFrame, level: float, days: int = 3) -> bool:
    if len(df) < days:
        return False
    return bool((df["Close"].iloc[-days:] > level).all())


def days_below_ma20(df: pd.DataFrame, days: int = 3) -> bool:
    if len(df) < days:
        return False
    recent = df.iloc[-days:]
    return bool((recent["Close"] < recent["MA20"]).all())


def in_range(x: float, low: float, high: float) -> bool:
    return low <= x <= high


def pnl_pct(close: float, cost: Optional[float]) -> Optional[float]:
    if cost is None or cost <= 0:
        return None
    return (close / cost - 1) * 100


# ---------- 紅綠燈規則 ----------

def evaluate_market() -> Dict[str, Any]:
    df = fetch_ohlcv("^TWII")
    row = df.iloc[-1]
    close = float(row["Close"])
    ma20 = float(row["MA20"])
    ma60 = float(row["MA60"])

    if close > ma20 and close > ma60:
        light = "🟢"
        status = "偏多"
        action = "可正常操作，但不要追高"
        reason = "大盤站上月線與季線"
    elif close < ma20 and close > ma60:
        light = "🟡"
        status = "震盪"
        action = "降低追價，保留現金"
        reason = "大盤跌破月線但仍守季線"
    else:
        light = "🔴"
        status = "轉弱"
        action = "暫停新買進，檢查持股"
        reason = "大盤跌破季線"

    return {
        "light": light,
        "status": status,
        "action": action,
        "reason": reason,
        "close": close,
        "ma20": ma20,
        "ma60": ma60,
    }


def signal_style(action_type: str) -> Tuple[str, str, str]:
    """
    回傳：燈號 emoji、中文狀態、CSS class
    """
    if action_type == "buy":
        return "🟢", "買進 / 加碼", "green-card"
    if action_type == "sell":
        return "🔴", "賣出 / 減碼", "red-card"
    return "🟡", "觀望 / 續抱", "yellow-card"


def evaluate_stock(pos: Dict[str, Any], market: Dict[str, Any]) -> Dict[str, Any]:
    df = fetch_ohlcv(pos["ticker"])
    row = df.iloc[-1]

    close = float(row["Close"])
    ma5 = float(row["MA5"])
    ma20 = float(row["MA20"])
    ma60 = float(row["MA60"])
    pct = pct_change_today(df)
    vol = volume_state(row)
    kbar = kbar_state(row)
    status, status_reason = tech_status(row)
    shares = int(pos.get("shares", 0))
    cost = pos.get("cost")
    profit = pnl_pct(close, cost)

    action_type = "hold"
    action = "續抱 / 觀望"
    reason = [status_reason]

    # 大盤轉弱時，所有買進訊號降級
    market_weak = market["status"] == "轉弱"

    ticker = pos["ticker"]

    if ticker == "8069.TWO":  # 元太
        if shares > 0:
            if in_range(close, 225, 235):
                action_type = "sell"
                action = "賣出 200 股"
                reason = ["元太位於 225～235 元，依 SOP 先鎖定部分獲利"]
            elif in_range(close, 245, 255):
                action_type = "sell"
                action = "賣出 100 股"
                reason = ["元太接近 250 元第一停利區"]
            elif in_range(close, 270, 280):
                action_type = "sell"
                action = "再賣出 100 股"
                reason = ["元太達 270～280 元主要停利區"]
            elif close >= 300:
                action_type = "sell"
                action = "若財報未上修，出清最後部位"
                reason = ["元太達 300 元以上，需 EPS 明顯上修才續抱"]
            elif close < 190:
                action_type = "sell"
                action = "大幅減碼 / 停損"
                reason = ["跌破 185～190 元，波段轉弱"]
            elif close < 196 and vol in ["放量", "爆量"]:
                action_type = "sell"
                action = "減碼至 200～300 股"
                reason = ["放量跌破成本 196 元"]
            elif in_range(close, 205, 210) and vol == "量縮" and not market_weak:
                action_type = "buy"
                action = "可買回 100～200 股"
                reason = ["回到 205～210 元支撐區且量縮整理"]
        else:
            if in_range(close, 205, 210) and vol == "量縮" and not market_weak:
                action_type = "buy"
                action = "可小量買進"
                reason = ["回到買進觀察區，且量縮"]

    elif ticker == "1504.TW":  # 東元
        if in_range(close, 70, 72) and vol == "量縮" and not market_weak:
            action_type = "buy"
            action = "買進 500 股"
            reason = ["東元回到 70～72 元買進區，且量縮守穩"]
        elif in_range(close, 66, 68) and close >= ma60 and not market_weak:
            action_type = "buy"
            action = "補到 1 張"
            reason = ["回到 66～68 元，且未跌破季線"]
        elif days_above(df, 75, 3) and not market_weak:
            action_type = "buy"
            action = "可小幅突破加碼 300～500 股"
            reason = ["站穩 75 元 3 天"]
        elif shares > 0 and in_range(close, 80, 82):
            action_type = "sell"
            action = "賣出 300～500 股"
            reason = ["達 80～82 元第一停利區"]
        elif shares > 0 and in_range(close, 85, 88):
            action_type = "sell"
            action = "再賣出 300 股"
            reason = ["達 85～88 元第二停利區"]
        elif shares > 0 and in_range(close, 90, 95):
            action_type = "sell"
            action = "出清或只留 200 股"
            reason = ["達 90～95 元高檔區"]
        elif shares > 0 and close < 65:
            action_type = "sell"
            action = "減碼一半"
            reason = ["跌破 63～65 元，波段轉弱"]
        elif close < 66:
            action_type = "hold"
            action = "暫停加碼"
            reason = ["跌破 66 元，不加碼"]

    elif ticker == "2356.TW":  # 英業達
        if pct >= 7:
            action_type = "hold"
            action = "不追高"
            reason = ["單日漲幅超過 7%，依 SOP 等回測"]
        elif in_range(close, 49, 51) and vol == "量縮" and not market_weak:
            action_type = "buy"
            action = "買進 500 股"
            reason = ["回到 49～51 元買進區，且量縮整理"]
        elif in_range(close, 46, 48) and vol == "量縮" and not market_weak:
            action_type = "buy"
            action = "補到 1 張"
            reason = ["回到 46～48 元，量縮可補部位"]
        elif days_above(df, 54, 3) and not market_weak:
            action_type = "buy"
            action = "可小幅突破加碼 300～500 股"
            reason = ["站穩 54 元 3 天"]
        elif shares > 0 and in_range(close, 58, 60):
            action_type = "sell"
            action = "賣出 300～500 股"
            reason = ["達 58～60 元第一停利區"]
        elif shares > 0 and in_range(close, 63, 65):
            action_type = "sell"
            action = "再賣出 300 股"
            reason = ["達 63～65 元第二停利區"]
        elif shares > 0 and close >= 68:
            action_type = "sell"
            action = "大部分出場"
            reason = ["達 68 元以上，除非財報明顯上修"]
        elif shares > 0 and close < 44:
            action_type = "sell"
            action = "停損大部分"
            reason = ["跌破 43～44 元，波段失敗"]
        elif shares > 0 and close < 46:
            action_type = "sell"
            action = "減碼一半"
            reason = ["跌破 46 元"]
        elif shares > 0 and days_below_ma20(df, 3):
            action_type = "sell"
            action = "減碼觀察"
            reason = ["跌破月線 3 天站不回"]

    elif ticker == "2891.TW":  # 中信金
        if in_range(close, 53, 55) and shares == 0 and not market_weak:
            action_type = "buy"
            action = "買進 1 張"
            reason = ["位於 53～55 元買進區，可作為防守部位"]
        elif in_range(close, 50, 52) and not market_weak:
            action_type = "buy"
            action = "可加碼零股"
            reason = ["位於 50～52 元，若金融股無重大利空可加碼"]
        elif close > 56 and status != "轉弱":
            action_type = "hold"
            action = "續抱"
            reason = ["突破 56 元並維持偏多"]
        elif shares > 0 and in_range(close, 60, 62):
            action_type = "sell"
            action = "賣出 300～500 股"
            reason = ["達 60～62 元第一停利區"]
        elif shares > 0 and close >= 65:
            action_type = "sell"
            action = "再賣出 300 股"
            reason = ["達 65 元以上第二停利區"]
        elif shares > 0 and close < 48:
            action_type = "sell"
            action = "減碼"
            reason = ["跌破 48 元，波段轉弱"]
        elif close < 50:
            action_type = "hold"
            action = "觀察，不急著砍"
            reason = ["跌破 50 元，先觀察金融股是否整體轉弱"]

    # 通用高風險 K 線
    if shares > 0 and ("爆量" in vol) and (kbar in ["長黑K", "長上影線"]):
        action_type = "sell"
        action = "減碼 / 停利檢查"
        reason.append("出現爆量長黑或長上影，可能有短線出貨風險")

    # 通用跌破季線
    if shares > 0 and close < ma60 and action_type == "hold":
        action_type = "sell"
        action = "減碼 / 停損檢查"
        reason.append("股價跌破季線，波段轉弱")

    light, light_text, card_class = signal_style(action_type)

    return {
        "name": pos["name"],
        "ticker": ticker,
        "role": pos.get("role", ""),
        "close": close,
        "pct": pct,
        "ma5": ma5,
        "ma20": ma20,
        "ma60": ma60,
        "shares": shares,
        "cost": cost,
        "profit": profit,
        "vol": vol,
        "kbar": kbar,
        "tech": status,
        "action": action,
        "reason": "；".join(reason),
        "light": light,
        "light_text": light_text,
        "card_class": card_class,
        "action_type": action_type,
        "market_value": close * shares,
    }


def risk_check(config: Dict[str, Any], results: List[Dict[str, Any]]) -> List[str]:
    warnings = []
    total_assets = float(config.get("total_assets", 200000))
    cash = float(config.get("cash", 0))
    growth = {"8069.TWO", "1504.TW", "2356.TW"}

    growth_value = sum(r["market_value"] for r in results if r["ticker"] in growth)
    total_stock_value = sum(r["market_value"] for r in results)

    for r in results:
        if total_assets > 0 and r["market_value"] / total_assets > 0.4:
            warnings.append(f"{r['name']}占總資產 {r['market_value'] / total_assets:.1%}，超過單一股票 40% 上限。")

    if total_assets > 0 and growth_value / total_assets > 0.7:
        warnings.append(f"成長股占比 {growth_value / total_assets:.1%}，高於 70%，建議增加現金或防守股。")

    if total_assets > 0 and cash / total_assets < 0.2:
        warnings.append(f"現金占比 {cash / total_assets:.1%}，低於 20%。")

    if not warnings:
        warnings.append("目前組合沒有明顯違反風控規則。")

    return warnings


# ---------- Streamlit UI ----------

st.set_page_config(
    page_title="台股紅綠燈波段提醒",
    page_icon="🚦",
    layout="wide",
)

st.markdown(
    """
<style>
.big-title {
    font-size: 2rem;
    font-weight: 800;
    margin-bottom: 0.2rem;
}
.subtle {
    color: #666;
    font-size: 0.95rem;
}
.signal-card {
    border-radius: 18px;
    padding: 18px 18px;
    margin-bottom: 12px;
    border: 1px solid rgba(0,0,0,0.08);
}
.green-card {
    background: linear-gradient(135deg, rgba(34,197,94,0.15), rgba(34,197,94,0.04));
    border-left: 8px solid #22c55e;
}
.yellow-card {
    background: linear-gradient(135deg, rgba(234,179,8,0.16), rgba(234,179,8,0.04));
    border-left: 8px solid #eab308;
}
.red-card {
    background: linear-gradient(135deg, rgba(239,68,68,0.16), rgba(239,68,68,0.04));
    border-left: 8px solid #ef4444;
}
.light {
    font-size: 2.6rem;
    line-height: 1;
}
.stock-name {
    font-size: 1.35rem;
    font-weight: 800;
}
.action {
    font-size: 1.2rem;
    font-weight: 800;
}
.metric-small {
    color: #555;
    font-size: 0.92rem;
}
</style>
""",
    unsafe_allow_html=True,
)

config = load_config()

st.markdown('<div class="big-title">🚦 台股紅綠燈波段提醒</div>', unsafe_allow_html=True)
st.markdown(
    f'<div class="subtle">最後更新：{datetime.now().strftime("%Y-%m-%d %H:%M:%S")}｜規則：綠燈買進/加碼、黃燈觀望/續抱、紅燈賣出/減碼</div>',
    unsafe_allow_html=True,
)

with st.sidebar:
    st.header("設定")
    total_assets = st.number_input("總資產", value=float(config.get("total_assets", 200000)), step=10000.0)
    cash = st.number_input("現金", value=float(config.get("cash", 20000)), step=1000.0)
    config["total_assets"] = total_assets
    config["cash"] = cash

    st.divider()
    st.subheader("持股設定")
    for i, p in enumerate(config["positions"]):
        with st.expander(f"{p['name']} {p['ticker']}", expanded=False):
            p["shares"] = int(st.number_input(f"{p['name']} 持股股數", value=int(p.get("shares", 0)), step=100, key=f"shares_{i}"))
            current_cost = p.get("cost")
            default_cost = 0.0 if current_cost is None else float(current_cost)
            cost_input = st.number_input(f"{p['name']} 成本，若無持股填 0", value=default_cost, step=1.0, key=f"cost_{i}")
            p["cost"] = None if cost_input <= 0 else float(cost_input)

    if st.button("儲存設定"):
        save_config(config)
        st.success("設定已儲存到 config.json")

    if st.button("重新抓資料"):
        st.cache_data.clear()
        st.rerun()

try:
    market = evaluate_market()
    market_class = {"偏多": "green-card", "震盪": "yellow-card", "轉弱": "red-card"}.get(market["status"], "yellow-card")
    st.markdown(
        f"""
<div class="signal-card {market_class}">
    <div class="light">{market['light']}</div>
    <div class="stock-name">大盤：{market['status']}</div>
    <div class="action">{market['action']}</div>
    <div class="metric-small">加權指數 {market['close']:.2f}｜月線 {market['ma20']:.2f}｜季線 {market['ma60']:.2f}</div>
    <div>{market['reason']}</div>
</div>
""",
        unsafe_allow_html=True,
    )

    results = []
    for p in config["positions"]:
        try:
            results.append(evaluate_stock(p, market))
        except Exception as e:
            st.error(f"{p['name']} 資料讀取失敗：{e}")

    cols = st.columns(2)
    for idx, r in enumerate(results):
        with cols[idx % 2]:
            profit_text = "—" if r["profit"] is None else f"{r['profit']:.2f}%"
            cost_text = "—" if r["cost"] is None else f"{r['cost']:.2f}"
            st.markdown(
                f"""
<div class="signal-card {r['card_class']}">
    <div class="light">{r['light']}</div>
    <div class="stock-name">{r['name']} {r['ticker']}｜{r['light_text']}</div>
    <div class="action">{r['action']}</div>
    <div class="metric-small">
        股價 {r['close']:.2f}｜漲跌 {r['pct']:.2f}%｜持股 {r['shares']} 股｜成本 {cost_text}｜損益 {profit_text}
    </div>
    <div class="metric-small">
        5日 {r['ma5']:.2f}｜20日 {r['ma20']:.2f}｜60日 {r['ma60']:.2f}｜{r['tech']}｜{r['vol']}｜{r['kbar']}
    </div>
    <div style="margin-top: 8px;">{r['reason']}</div>
</div>
""",
                unsafe_allow_html=True,
            )

    st.subheader("📊 明細表")
    table = pd.DataFrame(
        [
            {
                "股票": f"{r['name']} {r['ticker']}",
                "燈號": r["light_text"],
                "股價": round(r["close"], 2),
                "漲跌幅": f"{r['pct']:.2f}%",
                "技術": r["tech"],
                "持股": r["shares"],
                "成本": r["cost"],
                "損益%": None if r["profit"] is None else round(r["profit"], 2),
                "建議": r["action"],
                "理由": r["reason"],
            }
            for r in results
        ]
    )
    st.dataframe(table, use_container_width=True, hide_index=True)

    st.subheader("⚠️ 風險提醒")
    for w in risk_check(config, results):
        st.write("- " + w)

    st.caption("免責聲明：本工具只是把你設定的交易 SOP 自動化，不構成投資建議。台股資料可能延遲，請以下單系統報價為準。")

except Exception as e:
    st.error(f"系統錯誤：{e}")
