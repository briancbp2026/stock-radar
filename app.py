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
localS = LocalStorage()


def get_pos():
    raw = localS.getItem("my_private_trades")
    if not raw:
        return []
    try:
        return json.loads(raw) if isinstance(raw, str) else raw
    except Exception:
        return []


def save_pos(p):
    localS.setItem("my_private_trades", json.dumps(p))


conn = None
try:
    conn = st.connection("gsheets", type=GSheetsConnection)
except Exception:
    pass


def load_comm():
    cols = ["timestamp", "user", "ticker", "owned", "comment"]
    if conn is not None:
        try:
            df = conn.read(worksheet="Community", ttl=15)
            if df is not None and not df.empty:
                return df.dropna(how="all")
        except Exception:
            pass
    if "fb_comm" not in st.session_state:
        st.session_state.fb_comm = pd.DataFrame(columns=cols)
    return st.session_state.fb_comm


def save_comm(df):
    if conn is not None:
        try:
            conn.update(worksheet="Community", data=df)
            return True
        except Exception:
            pass
    st.session_state.fb_comm = df
    return False


with st.expander("📖 How to Use This App", expanded=False):
    st.write(
        "1. **My Private Trades:** Saved only in your device browser. Exit"
        " when Gap ≤ 0.50σ (Profit), ≥ 3.20σ (Stop), or Target Date hits."
    )
    st.write(
        "2. **Top 10 Radar:** Shared ratings for everyone. Look for Score >"
        " 75 and Gap > 2.0σ, and check news before trading."
    )
    st.write(
        "3. **Group Board:** Check 'I Own This' to suggest trades, or post any"
        " ticker to add it to the live scanner."
    )

st.subheader("1. 🔒 My Private Trades (This Device Only)")
my_pos = get_pos()

with st.expander("➕ Log a New Private Trade", expanded=False):
    c1, c2, c3 = st.columns(3)
    with c1:
        l_sym = st.text_input("Long Ticker", value="HD").upper().strip()
        l_sh = st.number_input("Long Shares", min_value=1, value=2)
        l_ent = st.number_input("Long Entry ($)", min_value=0.01, value=355.00)
    with c2:
        s_sym = (
            st.text_input("Short Ticker (Blank = Buy-Only)", value="")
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
        if st.button("Save Trade", type="primary"):
            my_pos.append({
                "long": l_sym,
                "long_shares": int(l_sh),
                "long_entry": float(l_ent),
                "short": s_sym if s_sym else None,
                "short_shares": int(s_sh),
                "short_entry": float(s_ent),
                "exit_date": ex_dt,
            })
            save_pos(my_pos)
            st.rerun()

if not my_pos:
    st.info("No active trades saved on this device yet.")
else:
    today_str = datetime.now().strftime("%Y-%m-%d")
    for idx, pos in enumerate(my_pos):
        l_sym = str(pos["long"]).strip().upper()
        s_raw = pos.get("short")
        s_sym = (
            str(s_raw).strip().upper()
            if s_raw and str(s_raw).strip().upper() not in ["NONE", "NAN", ""]
            else None
        )
        try:
            l_hist = yf.Ticker(l_sym).history(period="6mo")["Close"].dropna()
            l_curr = float(l_hist.iloc[-1])
            long_pnl = (l_curr - float(pos["long_entry"])) * int(
                pos["long_shares"]
            )
        except Exception:
            st.warning(f"Could not fetch {l_sym}")
            continue
        col_a, col_b, col_c, col_d = st.columns([2, 2, 3, 1])
        if s_sym:
            try:
                s_hist = (
                    yf.Ticker(s_sym).history(period="6mo")["Close"].dropna()
                )
                s_curr = float(s_hist.iloc[-1])
                short_pnl = (float(pos["short_entry"]) - s_curr) * int(
                    pos["short_shares"]
                )
                total_pnl = long_pnl + short_pnl
                al = pd.DataFrame({"L": l_hist, "S": s_hist}).dropna()
                sp = np.log(al["L"] / al["S"])
                zs = (sp - sp.rolling(60).mean()) / sp.rolling(60).std()
                gap = abs(float(zs.dropna().iloc[-1]))
                if gap <= 0.5:
                    msg = "🟢 TRADE OUT (Profit Target)"
                elif gap >= 3.2:
                    msg = "🔴 TRADE OUT (Stop-Loss)"
                elif today_str >= pos["exit_date"]:
                    msg = "🟡 TRADE OUT (Time Expired)"
                else:
                    msg = f"🔵 HOLD (Gap: {gap:.2f}σ)"
                col_a.markdown(
                    f"**Long {int(pos['long_shares'])} {l_sym} / Short"
                    f" {int(pos['short_shares'])} {s_sym}**"
                )
                col_b.metric("Live P&L", f"${total_pnl:+.2f}")
                col_c.markdown(f"**Status:** {msg}")
            except Exception:
                st.warning(f"Spread error for {s_sym}")
        else:
            msg = (
                "🟡 TRADE OUT (Time Expired)"
                if today_str >= pos["exit_date"]
                else f"🔵 HOLD (Exit: {pos['exit_date']})"
            )
            col_a.markdown(
                f"**Long {int(pos['long_shares'])} {l_sym}** @"
                f" ${float(pos['long_entry']):.2f}"
            )
            col_b.metric("Live P&L", f"${long_pnl:+.2f}")
            col_c.markdown(f"**Status:** {msg}")
        if col_d.button("Close", key=f"c_{idx}"):
            my_pos.pop(idx)
            save_pos(my_pos)
            st.rerun()

st.divider()
comm_df = load_comm()
extra_t = []
if not comm_df.empty and "ticker" in comm_df.columns:
    extra_t = [
        str(t).strip().upper()
        for t in comm_df["ticker"].dropna().unique()
        if str(t).strip().isalpha() and str(t).strip().upper() != "GENERAL"
    ]

st.subheader("2. 📊 Top 10 Market Correction Opportunities")
if st.button("🔄 Refresh Market Scan"):
    st.cache_data.clear()


@st.cache_data(ttl=900)
def scan_market(extras):
    try:
        base = [
            "HD",
            "LOW",
            "WMT",
            "TGT",
            "COST",
            "KO",
            "PEP",
            "V",
            "MA",
            "JPM",
            "BAC",
            "WFC",
            "GS",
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
            "XOM",
            "CVX",
            "CAT",
            "DE",
            "UPS",
            "FDX",
        ]
        uni = list(set(base + list(extras)))
        raw = yf.download(uni, period="1y", progress=False, threads=True)
        if raw.empty or "Close" not in raw:
            return pd.DataFrame()
        data = raw["Close"].dropna(axis=1)
        if data.shape[1] < 2:
            return pd.DataFrame()
        cmat = data.pct_change().dropna().corr()
        opps = []
        cols = data.columns
        for i in range(len(cols)):
            for j in range(i + 1, len(cols)):
                a, b = cols[i], cols[j]
                corr = cmat.loc[a, b]
                if corr >= 0.75:
                    sp = np.log(data[a] / data[b])
                    zs = (sp - sp.rolling(60).mean()) / sp.rolling(60).std()
                    if zs.dropna().empty:
                        continue
                    z = float(zs.dropna().iloc[-1])
                    if abs(z) >= 1.5:
                        slag = sp.shift(1).dropna()
                        sret = sp.diff().dropna()
                        slag = slag.loc[sret.index]
                        beta = np.polyfit(slag, sret, 1)[0]
                        if beta < 0:
                            days = int(
                                np.clip(round((-np.log(2) / beta) * 1.5), 2, 30)
                            )
                            sc = min(round(abs(z) * (corr**2) * 35, 1), 99.0)
                            act = (
                                f"Buy {b} / Short {a}"
                                if z > 0
                                else f"Buy {a} / Short {b}"
                            )
                            ex = (
                                datetime.now()
                                + timedelta(days=int(round(days * 1.4)))
                            ).strftime("%Y-%m-%d")
                            src = (
                                "⭐ Group"
                                if (a in extras or b in extras)
                                else "Core"
                            )
                            opps.append({
                                "Score": sc,
                                "Action": act,
                                "Gap": round(abs(z), 2),
                                "Corr": round(corr, 2),
                                "Days": days,
                                "Exit": ex,
                                "Source": src,
                            })
        df = pd.DataFrame(opps)
        if not df.empty:
            df = (
                df.sort_values(by="Score", ascending=False)
                .head(10)
                .reset_index(drop=True)
            )

