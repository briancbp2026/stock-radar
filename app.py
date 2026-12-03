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
            return True
        except Exception as e:
            st.error(f"Google Sheet save error: {e}")
    st.session_state.fallback_comm = updated_df
    return False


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

        try:
            l_hist = yf.Ticker(l_sym).history(period="6mo")["Close"].dropna()
            l_curr = float(l_hist.iloc[-1])
            long_pnl = (l_curr - float(pos["long_entry"])) * int(
                pos["long_shares"]
            )
        except Exception:
            st.warning(f"Could not fetch live price for {l_sym}.")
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
            except Exception:
                st.warning(f"Could not calculate pair spread for {s_sym}.")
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

comm_df = load_community()
community_tickers = []
if not comm_df.empty and "ticker" in comm_df.columns:
    community_tickers = [
        str(t).strip().upper()
        for t in comm_df["ticker"].dropna().unique()
        if str(t).strip().isalpha() and str(t).strip().upper() != "GENERAL"
    ]

st.subheader("2. 📊 Top 10 Market Correction Opportunities")
if st.button("🔄 Refresh Market Scan"):
    st.cache_data.clear()


@st.cache_data(ttl=900)
def scan_market(extra_tickers):
    try:
        base_universe = [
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
        universe = list(set(base_universe + list(extra_tickers)))
        raw = yf.download(
            universe, period="1y", progress=False, threads=True
        )
        if raw.empty or "Close" not in raw:
            return pd.DataFrame()
        data = raw["Close"].dropna(axis=1)
        if data.shape[1] < 2:
            return pd.DataFrame()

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
                            is_comm = (
                                "⭐ Group Pick"
                                if (a in extra_tickers or b in extra_tickers)
                                else "Core"
                            )
                            opps.append({
                                "Score (0-100)": score,
                                "Trade Action": action,
                                "Gap (Z-Score)": round(abs(z_score), 2),
                                "Correlation": round(corr, 2),
                                "Est. Days": est_days,
                                "Target Exit": exit_date,
                                "Source": is_comm,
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
    except Exception:
        return pd.DataFrame()


with st.spinner("Scanning market pairs..."):
    results_df = scan_market(tuple(community_tickers))

if results_df.empty:
    st.info(
        "Scan complete — no pairs met the strict gap filter right now, or"
        " Yahoo Finance is rate-limiting temporarily. Tap Refresh in a moment."
    )
else:
    st.dataframe(results_df, use_container_width=True)

st.divider()

st.subheader("3. 💬 Group Suggested Trades & Algorithm Notes")
st.caption(
    "Check '✅ I Own This' to highlight a stock under Group Suggested Trades, or"
    " type any ticker to add it to the scanner."
)

with st.form("community_form", clear_on_submit=True):
    f1, f2, f3 = st.columns([2, 2, 1])
    with f1:
        post_user = st.text_input(
            "Name / Initials (Optional)", placeholder="e.g., Brian"
        ).strip()
    with f2:
        post_ticker = (
            st.text_input("Stock Ticker (Adds to Scanner)", placeholder="e.g., PLTR")
            .upper()
            .strip()
        )
    with f3:
        st.write("")
        st.write("")
        is_owned = st.checkbox("✅ I Own This")

    post_comment = st.text_area(
        "Comment / News Context / Algorithm Idea",
        placeholder=(
            "e.g., PLTR and SNOW move together, or HD dropped on temporary"
            " weather news."
        ),
    ).strip()
    submitted = st.form_submit_button("Post to Group Board", type="primary")

    if submitted:
        if not post_ticker and not post_comment:
            st.warning("Please enter a stock ticker or a comment.")
        else:
            new_post = pd.DataFrame([{
                "timestamp": datetime.now().strftime("%Y-%m-%d %H:%M"),
                "user": post_user if post_user else "Anonymous",
                "ticker": post_ticker if post_ticker else "GENERAL",
                "owned": "✅ Owned" if is_owned else "Note",
                "comment": post_comment,
            }])
            updated_comm = pd.concat([comm_df, new_post], ignore_index=True)
            saved_to_sheet = save_community(updated_comm)
            if saved_to_sheet:
                st.success("Saved to Google Sheet & posted to group board!")
            else:
                st.warning(
                    "Posted for this session (check Google Sheet sharing if it"
                    " doesn't persist)."
                )
            st.rerun()

if not comm_df.empty:
    owned_df = comm_df[comm_df["owned"] == "✅ Owned"]
    if not owned_df.empty:
        st.markdown("#### ⭐ Suggested Trades (Owned by Group Members)")
        for _, r in owned_df.iloc[::-1].iterrows():
            st.info(
                f"**{r['ticker']}** — Owned by **{r['user']}**"
                f" ({r['timestamp']}): {r['comment']}"
            )

    st.markdown("#### Recent Group Notes & Ticker Additions")
    st.dataframe(
        comm_df.iloc[::-1][["timestamp", "user", "ticker", "owned", "comment"]],
        use_container_width=True,
        hide_index=True,
    )

