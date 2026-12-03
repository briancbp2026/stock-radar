from datetime import datetime, timedelta
import json
import numpy as np
import pandas as pd
import streamlit as st
from streamlit_gsheets import GSheetsConnection
from streamlit_local_storage import LocalStorage
import yfinance as yf

st.set_page_config(page_title="Market Correction Radar", layout="wide")
st.title("📈 Market Correction & Pairs Radar")

# Initialize browser local storage (private to each user's own phone/laptop)
localS = LocalStorage()


def get_my_positions():
    raw = localS.getItem("my_private_trades")
    if not raw:
        return []
    try:
        return json.loads(raw) if isinstance(raw, str) else raw
    except Exception:
        return []


def save_my_positions(pos_list):
    localS.setItem("my_private_trades", json.dumps(pos_list))


# Connect to shared Google Sheet for Community Board
conn = None
try:
    conn = st.connection("gsheets", type=GSheetsConnection)
except Exception:
    pass


def load_community():
    cols = ["timestamp", "user", "ticker", "owned", "comment"]
    if conn is not None:
        try:
            df = conn.read(worksheet="Community", ttl=15)
            if df is not None and not df.empty:
                return df.dropna(how="all")
        except Exception:
            pass
    if "fallback_comm" not in st.session_state:
        st.session_state.fallback_comm = pd.DataFrame(columns=cols)
    return st.session_state.fallback_comm


def save_community(updated_df):
    if conn is not None:
        try:
            conn.update(worksheet="Community", data=updated_df)
            return
        except Exception:
            pass
    st.session_state.fallback_comm = updated_df


# ==============================================================================
# 0. BUILT-IN DIRECTIONS
# ==============================================================================
with st.expander("📖 How to Use This App (Read First)", expanded=False):
    st.markdown("""
    ### How This Radar Works (Zero Logins Required)
    1. **My Private Trades (Section 1):** Any trade you add here is saved **directly inside your own device's browser**. Your friends cannot see your trades, and you cannot see theirs.
       * **🟢 TRADE OUT (Profit Target):** Gap closes to **≤ 0.50σ**.
       * **🔴 TRADE OUT (Stop-Loss):** Gap widens past **3.20σ**.
       * **🟡 TRADE OUT (Time Expired):** Target Exit Date reached.
    2. **Top 10 Market Radar (Section 2):** Everyone sees the exact same ratings. Look for **Score > 75** and **Gap > 2.0σ**, and check recent news before entering.
    3. **Group Intel & Suggested Trades (Section 3):** Check **"✅ I Own This"** to highlight your holdings for the group, post notes on why a stock moved, or type a new ticker—any ticker posted here automatically joins the live scanner!
    """)

# ==============================================================================
# SECTION 1: PRIVATE DEVICE POSITIONS (NO LOGIN NEEDED)
# ==============================================================================
st.subheader("1. 🔒 My Private Trades (Saved on This Device Only)")

my_positions = get_my_positions()

with st.expander("➕ Log a New Private Trade", expanded=False):
    c1, c2, c3 = st.columns(3)
    with c1:
        l_sym = st.text_input("Long Ticker (Buy)", value="HD").upper().strip()
        l_sh = st.number_input("Long Shares", min_value=1, value=2)
        l_ent = st.number_input("Long Entry ($)", min_value=0.01, value=355.00)
    with c2:
        s_sym = (
            st.text_input("Short Ticker (Blank for Buy-Only)", value="")
            .upper()
            .strip()
        )
        s_sh = st.number_input("Short Shares", min_value=0, value=0)
        s_ent = st.number_input("Short Entry ($)", min_value=0.00, value=0.00)
    with c3:
        h_days = st.number_input("Target Hold (Days)", min_value=1, value=14)
        ex_dt = (datetime.now() + timedelta(days=int(h_days))).strftime(
            "%Y-%m-%d"
        )
        st.write(f"Target Exit: **{ex_dt}**")
        if st.button("Save Trade to My Device", type="primary"):
            my_positions.append({
                "long": l_sym,
                "long_shares": int(l_sh),
                "long_entry": float(l_ent),
                "short": s_sym if s_sym else None,
                "short_shares": int(s_sh),
                "short_entry": float(s_ent),
                "exit_date": ex_dt,
            })
            save_my_positions(my_positions)
            st.success(f"Saved {l_sym} privately to your device!")
            st.rerun()

if not my_positions:
    st.info(
        "No active trades saved on this device yet. Tap '➕ Log a New Private"
        " Trade' above to add one."
    )
else:
    today_str = datetime.now().strftime("%Y-%m-%d")
    for idx, pos in enumerate(my_positions):
        l_sym = str(pos["long"]).strip().upper()
        s_raw = pos.get("short")
        s_sym = (
            str(s_raw).strip().upper()
            if s_raw and str(s_raw).strip().upper() not in ["NONE", "NAN", ""]
            else None
        )

        # Reliable single-ticker history fetch (prevents IndexError)
        l_hist = yf.Ticker(l_sym).history(period="6mo")["Close"].dropna()
        if l_hist.empty:
            st.warning(f"Could not fetch price data for {l_sym}.")
            continue

        l_curr = float(l_hist.iloc[-1])
        long_pnl = (l_curr - float(pos["long_entry"])) * int(pos["long_shares"])

        col_a, col_b, col_c, col_d = st.columns([2, 2, 3, 1])
        if s_sym:
            s_hist = yf.Ticker(s_sym).history(period="6mo")["Close"].dropna()
            if s_hist.empty:
                st.warning(f"Could not fetch price data for {s_sym}.")
                continue

            s_curr = float(s_hist.iloc[-1])
            short_pnl = (float(pos["short_entry"]) - s_curr) * int(
                pos["short_shares"]
            )
            total_pnl = long_pnl + short_pnl

            # Align dates before computing spread Z-score
            aligned = pd.DataFrame({"L": l_hist, "S": s_hist}).dropna()
            spread = np.log(aligned["L"] / aligned["S"])
            z_series = (
                spread - spread.rolling(60).mean()
            ) / spread.rolling(60).std()
            gap = abs(float(z_series.dropna().iloc[-1]))

            if gap <= 0.5:
                status = "🟢 TRADE OUT (Profit Target Hit)"
            elif gap >= 3.2:
                status = "🔴 TRADE OUT (Stop-Loss Hit)"
            elif today_str >= pos["exit_date"]:
                status = "🟡 TRADE OUT (Time Expired)"
            else:
                status = f"🔵 HOLD (Gap: {gap:.2f}σ → Target ≤ 0.50σ)"

            col_a.markdown(
                f"**Long {int(pos['long_shares'])} {l_sym} / Short"
                f" {int(pos['short_shares'])} {s_sym}**"
            )
            col_b.metric("Live P&L", f"${total_pnl:+.2f}")
            col_c.markdown(f"**Status:** {status}")
        else:
            status = (
                "🟡 TRADE OUT (Time Expired)"
                if today_str >= pos["exit_date"]
                else f"🔵 HOLD (Exit: {pos['exit_date']})"
            )
            col_a.markdown(
                f"**Long {int(pos['long_shares'])} {l_sym}** @"
                f" ${float(pos['long_entry']):.2f}"
            )
            col_b.metric("Live P&L", f"${long_pnl:+.2f}")
            col_c.markdown(f"**Status:** {status}")

        if col_d.button("Close", key=f"close_{idx}"):
            my_positions.pop(idx)
            save_my_positions(my_positions)
            st.rerun()

st.divider()

# ==============================================================================
# LOAD SHARED COMMUNITY BOARD (EXPANDS SCANNER TICKERS FOR EVERYONE)
# ==============================================================================
comm_df = load_community()
community_tickers = []
if not comm_df.empty and "ticker" in comm_df.columns:
    community_tickers = [
        str(t).strip().upper()
        for t in comm_df["ticker"].dropna().unique()
        if str(t).strip().isalpha() and str(t).strip().upper() != "GENERAL"
    ]

# ==============================================================================
# SECTION 2: SHARED TOP 10 MARKET CORRECTION RADAR
# ==============================================================================
st.subheader("2. 📊 Top 10 Market Correction Opportunities")
if st.button("🔄 Refresh Market Scan"):
    st.cache_data.clear()


@st.cache_data(ttl=900)
def scan_market(extra_tickers):
    base_universe = [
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
    universe = list(set(base_universe + list(extra_tickers)))
    raw = yf.download(universe, period="1y", progress=False)
    if raw.empty or "Close" not in raw:
        return pd.DataFrame()
    data = raw["Close"].dropna(axis=1)
    corr_matrix = data.pct_change().dropna().corr()
    opps = []
    cols = data.columns

    for i in range(len(cols)):
        for j in range(i + 1, len(cols)):
            a, b = cols[i], cols[j]
            corr = corr_matrix.loc[a, b]
            if corr >= 0.75:
                spread = np.log(data[a] / data[b])
                z_series = (
                    spread - spread.rolling(60).mean()
                ) / spread.rolling(60).std()
                if z_series.dropna().empty:
                    continue
                z_score = float(z_series.dropna().iloc[-1])
