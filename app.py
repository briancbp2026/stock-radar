from datetime import datetime, timedelta
import numpy as np
import pandas as pd
import streamlit as st
from streamlit_gsheets import GSheetsConnection
import yfinance as yf

st.set_page_config(page_title="Market Correction Radar", layout="wide")
st.title("📈 Market Correction & Pairs Radar")

# ==============================================================================
# 0. BUILT-IN DIRECTIONS FOR YOU & YOUR FRIENDS
# ==============================================================================
with st.expander("📖 How to Use This App (Read First)", expanded=False):
    st.markdown("""
    ### Your 5-Step Daily Routine (Run After 4:00 PM ET)
    1. **Check Open Positions First (Section 1):** Look at any active trade you hold.
       * **🟢 TRADE OUT (Profit Target):** The gap (`Gap_Z`) has shrunk to **0.50σ or less**. Lock in your gain.
       * **🔴 TRADE OUT (Stop-Loss):** The gap stretched past **3.20σ**. Cut losses early.
       * **🟡 TRADE OUT (Time Expired):** You reached your Target Exit Date.
       * **🔵 HOLD:** The gap is still closing within your target window.
    2. **Scan Only the Top 1–3 Opportunities (Section 2):** Focus on setups with a **Score above 75** and a **Gap above 2.0σ**.
    3. **Do a 30-Second News Check:** Before trading a pair, search both tickers on Yahoo Finance or Google News. Skip the trade if one stock dropped due to bad earnings, a lawsuit, or a CEO exit.
    4. **Size Your Trade Equally in Dollars:** If buying/shorting a pair, put equal dollar amounts on each side (e.g., $500 of the Buy stock and $500 of the Short stock). For **Buy-Only** trades, leave the Short Ticker box blank.
    5. **Save Trades Permanently via Google Sheets:** Trades added directly inside the app's form last for your current browser session. To save trades permanently across devices, connect a Google Sheet under **Settings → Secrets** or add rows directly to your linked sheet.
    """)

# ==============================================================================
# LOAD POSITIONS (FROM GOOGLE SHEET IF CONNECTED, PLUS CURRENT SESSION)
# ==============================================================================
if "positions" not in st.session_state:
    st.session_state.positions = []
    # Try loading permanent positions from Google Sheets if configured in Secrets
    try:
        conn = st.connection("gsheets", type=GSheetsConnection)
        sheet_df = conn.read(ttl=60).dropna(subset=["long"])
        for _, row in sheet_df.iterrows():
            s_val = str(row.get("short", "")).strip().upper()
            if s_val in ["", "NONE", "NAN"]:
                s_val = None
            st.session_state.positions.append({
                "long": str(row["long"]).strip().upper(),
                "long_shares": int(row["long_shares"]),
                "long_entry": float(row["long_entry"]),
                "short": s_val,
                "short_shares": (
                    int(row["short_shares"])
                    if pd.notna(row.get("short_shares"))
                    else 0
                ),
                "short_entry": (
                    float(row["short_entry"])
                    if pd.notna(row.get("short_entry"))
                    else 0.0
                ),
                "exit_date": str(row["exit_date"]).strip(),
            })
    except Exception:
        pass  # Falls back cleanly to session-only mode if no Google Sheet is linked yet

# ==============================================================================
# 1. ADD NEW POSITION FORM
# ==============================================================================
with st.expander("➕ Add a New Trade to Track", expanded=False):
    col1, col2, col3 = st.columns(3)
    with col1:
        long_sym = st.text_input("Long Ticker (Buy)", value="HD").upper().strip()
        long_shares = st.number_input("Long Shares", min_value=1, value=2)
        long_entry = st.number_input(
            "Long Entry Price ($)", min_value=0.01, value=355.00
        )
    with col2:
        short_sym = (
            st.text_input("Short Ticker (Leave blank for Buy-Only)", value="")
            .upper()
            .strip()
        )
        short_shares = st.number_input("Short Shares", min_value=0, value=0)
        short_entry = st.number_input(
            "Short Entry Price ($)", min_value=0.00, value=0.00
        )
    with col3:
        hold_days = st.number_input("Target Hold (Days)", min_value=1, value=14)
        exit_dt = (datetime.now() + timedelta(days=int(hold_days))).strftime(
            "%Y-%m-%d"
        )
        st.write(f"Target Exit Date: **{exit_dt}**")
        if st.button("Save Trade to Dashboard", type="primary"):
            st.session_state.positions.append({
                "long": long_sym,
                "long_shares": long_shares,
                "long_entry": long_entry,
                "short": short_sym if short_sym else None,
                "short_shares": short_shares,
                "short_entry": short_entry,
                "exit_date": exit_dt,
            })
            st.success(f"Added {long_sym} position!")

# ==============================================================================
# 2. MY OPEN POSITIONS DASHBOARD
# ==============================================================================
st.subheader("1. My Open Positions & Action Status")
today_str = datetime.now().strftime("%Y-%m-%d")

if not st.session_state.positions:
    st.info(
        "No active trades tracked yet. Tap 'Add a New Trade to Track' above to"
        " log one."
    )
else:
    for idx, pos in enumerate(st.session_state.positions):
        l_sym = pos["long"]
        s_sym = pos["short"]
        tickers = [l_sym, s_sym] if s_sym else [l_sym]
        p_data = yf.download(tickers, period="6mo", progress=False)["Close"]

        l_curr = (
            float(p_data[l_sym].iloc[-1]) if s_sym else float(p_data.iloc[-1])
        )
        long_pnl = (l_curr - pos["long_entry"]) * pos["long_shares"]

        c1, c2, c3, c4 = st.columns([2, 2, 3, 1])
        if s_sym:
            s_curr = float(p_data[s_sym].iloc[-1])
            short_pnl = (pos["short_entry"] - s_curr) * pos["short_shares"]
            total_pnl = long_pnl + short_pnl

            spread = np.log(p_data[l_sym] / p_data[s_sym])
            z_curr = float(
                (
                    (spread - spread.rolling(60).mean())
                    / spread.rolling(60).std()
                ).iloc[-1]
            )
            gap = abs(z_curr)

            if gap <= 0.5:
                action_msg = "🟢 TRADE OUT (Profit Target Hit)"
            elif gap >= 3.2:
                action_msg = "🔴 TRADE OUT (Stop-Loss Hit)"
            elif today_str >= pos["exit_date"]:
                action_msg = "🟡 TRADE OUT (Time Expired)"
            else:
                action_msg = f"🔵 HOLD (Gap: {gap:.2f}σ → Target ≤ 0.50σ)"

            c1.markdown(
                f"**Long {pos['long_shares']} {l_sym} / Short"
                f" {pos['short_shares']} {s_sym}**"
            )
            c2.metric("Live P&L", f"${total_pnl:+.2f}")
            c3.markdown(f"**Status:** {action_msg}")
        else:
            action_msg = (
                "🟡 TRADE OUT (Time Expired)"
                if today_str >= pos["exit_date"]
                else f"🔵 HOLD (Exit: {pos['exit_date']})"
            )
            c1.markdown(
                f"**Long {pos['long_shares']} {l_sym}** @ ${pos['long_entry']}"
            )
            c2.metric("Live P&L", f"${long_pnl:+.2f}")
            c3.markdown(f"**Status:** {action_msg}")

        if c4.button("Close", key=f"del_{idx}"):
            st.session_state.positions.pop(idx)
            st.rerun()

st.divider()

# ==============================================================================
# 3. TOP 10 MARKET CORRECTION RADAR
# ==============================================================================
st.subheader("2. Top 10 Market Correction Opportunities")
if st.button("🔄 Refresh Market Scan"):
    st.cache_data.clear()


@st.cache_data(ttl=900)
def scan_market():
    universe = [
        "HD",
        "LOW",
        "WMT",
        "TGT",
        "COST",
        "KO",
        "PEP",
        "MCD",
        "SBUX",
        "V",
        "MA",
        "AXP",
        "JPM",
        "BAC",
        "WFC",
        "GS",
        "MS",
        "NVDA",
        "AMD",
        "AVGO",
        "TSM",
        "ASML",
        "AMAT",
        "LRCX",
        "AAPL",
        "MSFT",
        "GOOGL",
        "META",
        "AMZN",
        "UNH",
        "HUM",
        "CVS",
        "JNJ",
        "PFE",
        "MRK",
        "XOM",
        "CVX",
        "COP",
        "CAT",
        "DE",
        "UPS",
        "FDX",
    ]
    data = yf.download(universe, period="1y", progress=False)["Close"].dropna(
        axis=1
    )
    corr_matrix = data.pct_change().dropna().corr()
    opps = []
    cols = data.columns

    for i in range(len(cols)):
        for j in range(i + 1, len(cols)):
            a, b = cols[i], cols[j]
            corr = corr_matrix.loc[a, b]
            if corr >= 0.75:
                spread = np.log(data[a] / data[b])
                z_score = float(
                    (
                        (spread - spread.rolling(60).mean())
                        / spread.rolling(60).std()
                    ).iloc[-1]
                )
                if abs(z_score) >= 1.5:
                    s_lag = spread.shift(1).dropna()
                    s_ret = spread.diff().dropna()
                    s_lag = s_lag.loc[s_ret.index]
                    beta = np.polyfit(s_lag, s_ret, 1)[0]
                    if beta < 0:
                        est_days = int(
                            np.clip(round((-np.log(2) / beta) * 1.5), 2, 30)
                        )
                        score = min(
                            round(abs(z_score) * (corr**2) * 35, 1), 99.0
                        )
