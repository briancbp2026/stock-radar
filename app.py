from datetime import datetime, timedelta
import numpy as np
import pandas as pd
import streamlit as st
import yfinance as yf

st.set_page_config(page_title="Market Correction Radar", layout="wide")
st.title("📈 Market Correction & Pairs Radar")

# Initialize session storage for active positions
if "positions" not in st.session_state:
    st.session_state.positions = []

# ==============================================================================
# 1. ADD NEW POSITION FORM (Clean Input Boxes)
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
            st.text_input("Short Ticker (Optional)", value="LOW")
            .upper()
            .strip()
        )
        short_shares = st.number_input("Short Shares", min_value=0, value=3)
        short_entry = st.number_input(
            "Short Entry Price ($)", min_value=0.00, value=236.00
        )
    with col3:
        hold_days = st.number_input("Target Hold (Days)", min_value=1, value=14)
        exit_dt = (datetime.now() + timedelta(days=int(hold_days))).strftime(
            "%Y-%m-%d"
        )
        st.write(f"Target Exit Date: **{exit_dt}**")
        if st.button("Save Trade", type="primary"):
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
                        action = (
                            f"Buy {b} / Short {a}"
                            if z_score > 0
                            else f"Buy {a} / Short {b}"
                        )
                        exit_date = (
                            datetime.now()
                            + timedelta(days=int(round(est_days * 1.4)))
                        ).strftime("%Y-%m-%d")
                        opps.append({
                            "Score (0-100)": score,
                            "Trade Action": action,
                            "Gap (Z-Score)": round(abs(z_score), 2),
                            "Correlation": round(corr, 2),
                            "Est. Days": est_days,
                            "Target Exit": exit_date,
                        })
    df = pd.DataFrame(opps)
    if not df.empty:
        df = (
            df.sort_values(by="Score (0-100)", ascending=False)
            .head(10)
            .reset_index(drop=True)
        )
        df.index = df.index + 1
    return df


with st.spinner("Scanning market pairs..."):
    results_df = scan_market()

if results_df.empty:
    st.warning("No high-probability gaps met the filter today.")
else:
    st.dataframe(results_df, use_container_width=True)
