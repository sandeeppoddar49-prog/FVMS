import streamlit as st
import pandas as pd
import sqlite3
import os
from datetime import date
from users import USERS

# ─── PAGE CONFIG ────────────────────────────────────────────────────────────
st.set_page_config(page_title="FVMS Dashboard", layout="wide", page_icon="📋")

# ─── CONSTANTS ───────────────────────────────────────────────────────────────
DB_PATH = os.path.join(os.path.dirname(__file__), "data", "fvms.db")
TABLE   = "allocation_data"

AGING_ORDER = ["0-3 Days", "4-7 Days", "8-15 Days", "15+ Days", "Unknown"]
SLA_ORDER   = ["On Track", "Warning", "Critical", "Unknown"]

SLA_COLORS = {
    "On Track": "🟢",
    "Warning":  "🟡",
    "Critical": "🔴",
    "Unknown":  "⚪",
}

# ─── HELPERS ─────────────────────────────────────────────────────────────────
def get_conn():
    os.makedirs(os.path.dirname(DB_PATH), exist_ok=True)
    return sqlite3.connect(DB_PATH, check_same_thread=False)


def load_data(conn) -> pd.DataFrame:
    try:
        df = pd.read_sql(f"SELECT * FROM {TABLE}", conn)
    except Exception:
        return pd.DataFrame()
    df.columns = df.columns.str.strip()

    # ── Assigned IO ──
    if "Executive Name" in df.columns:
        df["Assigned IO"] = df["Executive Name"].astype(str).str.strip()
    elif "Assigned IO" not in df.columns:
        df["Assigned IO"] = "Unknown"

    # ── Aging ──
    if "Close Date" in df.columns:
        df["Close Date"] = pd.to_datetime(df["Close Date"], errors="coerce")
        df["Aging Days"] = (pd.Timestamp.today() - df["Close Date"]).dt.days
    else:
        df["Aging Days"] = None

    def aging_bucket(d):
        if pd.isna(d): return "Unknown"
        if d <= 3:     return "0-3 Days"
        if d <= 7:     return "4-7 Days"
        if d <= 15:    return "8-15 Days"
        return "15+ Days"

    def sla_status(d):
        if pd.isna(d): return "Unknown"
        if d <= 7:     return "On Track"
        if d <= 15:    return "Warning"
        return "Critical"

    df["Aging Bucket"] = df["Aging Days"].apply(aging_bucket)
    df["SLA Status"]   = df["Aging Days"].apply(sla_status)
    return df


def col(df, name):
    """Safe column check."""
    return name in df.columns


# ─── LOGIN ───────────────────────────────────────────────────────────────────
if "logged_in" not in st.session_state:
    st.session_state.logged_in = False

if not st.session_state.logged_in:
    st.markdown(
        "<h1 style='text-align:center;margin-top:80px'>🔐 FVMS Login</h1>",
        unsafe_allow_html=True,
    )
    _, col_form, _ = st.columns([2, 1.2, 2])
    with col_form:
        with st.form("login_form"):
            username = st.text_input("Username")
            password = st.text_input("Password", type="password")
            submitted = st.form_submit_button("Login", use_container_width=True)

        if submitted:
            if username in USERS and USERS[username]["password"] == password:
                st.session_state.logged_in = True
                st.session_state.user      = username
                st.session_state.role      = USERS[username]["role"]
                st.rerun()
            else:
                st.error("Invalid username or password.")
    st.stop()

# ─── SIDEBAR ─────────────────────────────────────────────────────────────────
role = st.session_state.role
user = st.session_state.user

with st.sidebar:
    st.image("https://img.icons8.com/fluency/96/dashboard.png", width=60)
    st.markdown(f"### 📋 FVMS System")
    st.success(f"👤 {user}")
    st.info(f"🎭 Role: **{role}**")
    st.markdown("---")

    page = st.radio(
        "Navigation",
        ["🏠 Dashboard", "📊 Aging Analysis", "🚨 SLA Tracker",
         "👤 IO Workload", "🏢 Client View", "🔍 Search", "📤 Upload Data"],
        label_visibility="collapsed",
    )

    st.markdown("---")
    if st.button("🚪 Logout", use_container_width=True):
        for k in list(st.session_state.keys()):
            del st.session_state[k]
        st.rerun()

# ─── DATA LOAD ───────────────────────────────────────────────────────────────
conn = get_conn()
df   = load_data(conn)
empty = df.empty

# Role-based filter: IO sees only their own data
if role == "IO" and not empty and col(df, "Assigned IO"):
    display_name = USERS[user].get("display_name", user)
    df = df[df["Assigned IO"].str.lower() == user.lower()]

# ─── DASHBOARD ───────────────────────────────────────────────────────────────
if page == "🏠 Dashboard":
    st.title("📋 FVMS Dashboard")

    if empty:
        st.warning("No data loaded yet. Go to **Upload Data** to import an Excel file.")
        st.stop()

    # KPIs
    k1, k2, k3, k4, k5 = st.columns(5)
    k1.metric("📁 Total Cases",  len(df))
    k2.metric("🏢 Clients",      df["Client Name"].nunique()  if col(df,"Client Name")  else 0)
    k3.metric("👤 IOs",          df["Assigned IO"].nunique()  if col(df,"Assigned IO")  else 0)
    k4.metric("🗺️ States",       df["State"].nunique()        if col(df,"State")        else 0)
    k5.metric("🔴 Critical",     len(df[df["SLA Status"]=="Critical"]))

    st.markdown("---")

    # SLA Summary
    c1, c2 = st.columns(2)
    with c1:
        st.subheader("SLA Status Summary")
        sla_df = df["SLA Status"].value_counts().reindex(SLA_ORDER, fill_value=0).reset_index()
        sla_df.columns = ["Status", "Count"]
        sla_df[""] = sla_df["Status"].map(SLA_COLORS)
        st.dataframe(sla_df[["", "Status", "Count"]], hide_index=True, use_container_width=True)

    with c2:
        st.subheader("Aging Bucket Summary")
        aging_df = df["Aging Bucket"].value_counts().reindex(AGING_ORDER, fill_value=0).reset_index()
        aging_df.columns = ["Bucket", "Count"]
        st.dataframe(aging_df, hide_index=True, use_container_width=True)

    st.markdown("---")

    # Client-wise
    if col(df, "Client Name"):
        st.subheader("Client-wise Cases")
        cl = df.groupby("Client Name").size().reset_index(name="Cases").sort_values("Cases", ascending=False)
        st.bar_chart(cl.set_index("Client Name"))

    # Critical cases preview
    st.subheader("🔴 Critical Cases (15+ Days)")
    crit = df[df["Aging Bucket"] == "15+ Days"]
    if crit.empty:
        st.success("No critical cases!")
    else:
        display_cols = [c for c in ["Claim Number","Client Name","Assigned IO","State","Aging Days","SLA Status"] if col(df, c)]
        st.dataframe(crit[display_cols].sort_values("Aging Days", ascending=False) if "Aging Days" in display_cols else crit[display_cols],
                     hide_index=True, use_container_width=True)

# ─── AGING ANALYSIS ──────────────────────────────────────────────────────────
elif page == "📊 Aging Analysis":
    st.title("📊 Aging Analysis")

    if empty:
        st.warning("No data. Please upload data first.")
        st.stop()

    tabs = st.tabs(["By Bucket", "By Client", "By IO", "Detail Table"])

    with tabs[0]:
        aging_df = df["Aging Bucket"].value_counts().reindex(AGING_ORDER, fill_value=0).reset_index()
        aging_df.columns = ["Bucket", "Cases"]
        st.bar_chart(aging_df.set_index("Bucket"))
        st.dataframe(aging_df, hide_index=True, use_container_width=True)

    with tabs[1]:
        if col(df, "Client Name"):
            pivot = df.groupby(["Client Name","Aging Bucket"]).size().unstack(fill_value=0)
            pivot = pivot.reindex(columns=[c for c in AGING_ORDER if c in pivot.columns])
            st.dataframe(pivot, use_container_width=True)

    with tabs[2]:
        if col(df, "Assigned IO"):
            pivot = df.groupby(["Assigned IO","Aging Bucket"]).size().unstack(fill_value=0)
            pivot = pivot.reindex(columns=[c for c in AGING_ORDER if c in pivot.columns])
            st.dataframe(pivot, use_container_width=True)

    with tabs[3]:
        display_cols = [c for c in ["Claim Number","Client Name","Assigned IO","State","Close Date","Aging Days","Aging Bucket","SLA Status"] if col(df, c)]
        st.dataframe(df[display_cols].sort_values("Aging Days", ascending=False) if "Aging Days" in display_cols else df[display_cols],
                     hide_index=True, use_container_width=True)

# ─── SLA TRACKER ─────────────────────────────────────────────────────────────
elif page == "🚨 SLA Tracker":
    st.title("🚨 SLA Tracker")

    if empty:
        st.warning("No data. Please upload data first.")
        st.stop()

    filter_status = st.multiselect("Filter by SLA Status", SLA_ORDER, default=SLA_ORDER)
    filtered = df[df["SLA Status"].isin(filter_status)]

    c1, c2, c3 = st.columns(3)
    c1.metric("🟢 On Track",  len(df[df["SLA Status"]=="On Track"]))
    c2.metric("🟡 Warning",   len(df[df["SLA Status"]=="Warning"]))
    c3.metric("🔴 Critical",  len(df[df["SLA Status"]=="Critical"]))

    st.markdown("---")
    display_cols = [c for c in ["Claim Number","Client Name","Assigned IO","State","Close Date","Aging Days","SLA Status"] if col(df, c)]
    st.dataframe(
        filtered[display_cols].sort_values("Aging Days", ascending=False) if "Aging Days" in display_cols else filtered[display_cols],
        hide_index=True, use_container_width=True
    )

# ─── IO WORKLOAD ─────────────────────────────────────────────────────────────
elif page == "👤 IO Workload":
    st.title("👤 IO Workload Distribution")

    if role not in ("Admin", "Manager", "RW"):
        st.error("Access denied. Only Admin / Manager / RW can view this page.")
        st.stop()

    if empty:
        st.warning("No data. Please upload data first.")
        st.stop()

    io_df = (df.groupby("Assigned IO")
               .agg(Cases=("Assigned IO","count"))
               .reset_index()
               .sort_values("Cases", ascending=False))

    # Add SLA breakdown per IO
    sla_break = df.groupby(["Assigned IO","SLA Status"]).size().unstack(fill_value=0)
    sla_break = sla_break.reindex(columns=[c for c in SLA_ORDER if c in sla_break.columns])
    io_df = io_df.set_index("Assigned IO").join(sla_break).reset_index()

    st.dataframe(io_df, hide_index=True, use_container_width=True)
    st.markdown("---")
    st.bar_chart(io_df.set_index("Assigned IO")["Cases"])

# ─── CLIENT VIEW ─────────────────────────────────────────────────────────────
elif page == "🏢 Client View":
    st.title("🏢 Client-wise View")

    if empty:
        st.warning("No data. Please upload data first.")
        st.stop()

    if col(df, "Client Name"):
        clients = sorted(df["Client Name"].dropna().unique())
        selected = st.selectbox("Select Client", ["-- All --"] + list(clients))
        filtered = df if selected == "-- All --" else df[df["Client Name"] == selected]
    else:
        filtered = df
        selected = "-- All --"

    st.metric("Cases", len(filtered))
    display_cols = [c for c in ["Claim Number","Client Name","Assigned IO","State","Close Date","Aging Bucket","SLA Status"] if col(df, c)]
    st.dataframe(filtered[display_cols], hide_index=True, use_container_width=True)

# ─── SEARCH ──────────────────────────────────────────────────────────────────
elif page == "🔍 Search":
    st.title("🔍 Search Claims")

    if empty:
        st.warning("No data. Please upload data first.")
        st.stop()

    query = st.text_input("Search by Claim Number, Client, IO, or State")

    if query:
        mask = pd.Series([False] * len(df), index=df.index)
        for c in ["Claim Number","Client Name","Assigned IO","State"]:
            if col(df, c):
                mask |= df[c].astype(str).str.contains(query, case=False, na=False)
        result = df[mask]
        st.success(f"Found {len(result)} record(s)")
        display_cols = [c for c in ["Claim Number","Client Name","Assigned IO","State","Close Date","Aging Days","Aging Bucket","SLA Status"] if col(df, c)]
        st.dataframe(result[display_cols], hide_index=True, use_container_width=True)
    else:
        st.info("Type a search term above.")

# ─── UPLOAD DATA ─────────────────────────────────────────────────────────────
elif page == "📤 Upload Data":
    st.title("📤 Upload Allocation Sheet")

    if role not in ("Admin", "Manager", "RW"):
        st.error("Access denied. Only Admin / Manager / RW can upload data.")
        st.stop()

    uploaded = st.file_uploader(
        "Select Excel file (.xlsx)", type=["xlsx"],
        help="Upload the allocation tracker Excel sheet"
    )

    if uploaded:
        try:
            df_upload = pd.read_excel(uploaded)
            df_upload.columns = df_upload.columns.str.strip()
            st.success(f"✅ Preview: {len(df_upload)} rows, {len(df_upload.columns)} columns")
            st.dataframe(df_upload.head(10), hide_index=True, use_container_width=True)

            mode = st.radio("Import mode", ["Replace all existing data", "Append to existing data"])
            if_exists = "replace" if "Replace" in mode else "append"

            if st.button("🚀 Import to Database", type="primary"):
                with get_conn() as c:
                    df_upload.to_sql(TABLE, c, if_exists=if_exists, index=False)
                st.success(f"✅ {len(df_upload)} records imported successfully!")
                st.rerun()
        except Exception as e:
            st.error(f"Error reading file: {e}")

    st.markdown("---")
    st.subheader("Current Database Stats")
    if not empty:
        st.info(f"📁 **{len(df)}** records currently in database")
        if role == "Admin":
            if st.button("🗑️ Clear all data", type="secondary"):
                with get_conn() as c:
                    c.execute(f"DROP TABLE IF EXISTS {TABLE}")
                st.warning("Database cleared.")
                st.rerun()
    else:
        st.info("Database is empty. Upload an Excel file to get started.")

# ─── FOOTER ──────────────────────────────────────────────────────────────────
st.markdown("---")
st.caption("FVMS Dashboard · Field Verification Management System")

conn.close()
