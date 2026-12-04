import glob
import io
import json
import os
import re
import threading
import time
import webbrowser
from datetime import datetime
import pandas as pd
import streamlit as st
from config import AI_PROVIDER, GEMINI_MODEL, URL
from detail_parser import flatten_tender_dict
from notifier import save_outputs, send_email_alert
from scraper import scrape_tenders
from tender_search import search_tender_by_id


class _TenderBackgroundSync:
    def __init__(self):
        self._lock = threading.Lock()
        self._startup_triggered = False
        self.status = {
            "running": False,
            "fetched": 0,
            "new_count": 0,
            "finished_at": "",
            "last_epoch": 0.0,
            "message": "Idle",
        }

    def get_status(self):
        with self._lock:
            return dict(self.status)

    def maybe_auto_sync(self, cooldown: int = 1800):
        with self._lock:
            if self.status["running"]:
                return False
            now = time.time()
            if not self._startup_triggered or (now - self.status["last_epoch"]) >= cooldown:
                self._startup_triggered = True
                return self._start_locked()
            return False

    def trigger(self):
        with self._lock:
            if self.status["running"]:
                return False
            self._startup_triggered = True
            return self._start_locked()

    def _start_locked(self):
        self.status.update({"running": True, "message": "Fetching newly published tenders..."})
        threading.Thread(target=self._worker, daemon=True, name="TenderBackgroundSync").start()
        return True

    def _worker(self):
        try:
            fresh = scrape_tenders(limit=15, max_pages=1, extract_deep=True, download_docs=False, headless=True)
            existing = []
            if os.path.exists("extracted_tenders.json"):
                try:
                    with open("extracted_tenders.json", "r", encoding="utf-8") as f:
                        data = json.load(f)
                        if isinstance(data, list):
                            existing = data
                except Exception:
                    pass

            existing_ids = {t.get("Tender ID") for t in existing if t.get("Tender ID")}
            fresh_ids = {t.get("Tender ID") for t in fresh if t.get("Tender ID")}
            new_count = len([tid for tid in fresh_ids if tid not in existing_ids])

            merged = list(fresh)
            for item in existing:
                if item.get("Tender ID") not in fresh_ids:
                    merged.append(item)

            if merged:
                with open("extracted_tenders.json", "w", encoding="utf-8") as f:
                    json.dump(merged, f, indent=4, ensure_ascii=False)
                pd.DataFrame([flatten_tender_dict(t) for t in merged]).to_csv("extracted_tenders.csv", index=False, encoding="utf-8")
                try:
                    st.cache_data.clear()
                except Exception:
                    pass

            with self._lock:
                self.status.update({
                    "running": False,
                    "fetched": len(fresh),
                    "new_count": new_count,
                    "finished_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                    "last_epoch": time.time(),
                    "message": f"Synced {len(fresh)} latest (+{new_count} new)",
                })
        except Exception as e:
            with self._lock:
                self.status.update({
                    "running": False,
                    "finished_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                    "last_epoch": time.time(),
                    "message": f"Sync note: {str(e)[:80]}",
                })


@st.cache_resource
def get_tender_sync_manager():
    return _TenderBackgroundSync()

# Page configuration
st.set_page_config(
    page_title="India eProcurement Tenders Hub",
    page_icon="🏛️",
    layout="wide",
    initial_sidebar_state="expanded",
)

# Custom CSS for polished interface
st.markdown(
    """
    <style>
    .main-header {
        font-size: 2.2rem;
        font-weight: 700;
        color: #1E3A8A;
        margin-bottom: 0.1rem;
    }
    .sub-header {
        font-size: 0.95rem;
        color: #4B5563;
        margin-bottom: 1.2rem;
    }
    .status-badge {
        display: inline-block;
        padding: 0.2rem 0.5rem;
        border-radius: 9999px;
        font-size: 0.75rem;
        font-weight: 600;
        background-color: #DEF7EC;
        color: #03543F;
        margin-right: 0.4rem;
    }
    .badge-blue {
        background-color: #EBF5FF;
        color: #1E429F;
    }
    .badge-amber {
        background-color: #FEF3C7;
        color: #92400E;
    }
    .tender-card {
        background-color: #F8FAFC;
        border: 1px solid #E2E8F0;
        border-radius: 0.6rem;
        padding: 1.1rem;
        margin-top: 0.8rem;
        margin-bottom: 0.8rem;
    }
    .tender-title {
        font-size: 1.15rem;
        font-weight: 600;
        color: #1E293B;
        margin-bottom: 0.4rem;
    }
    .doc-badge {
        display: inline-block;
        padding: 0.15rem 0.45rem;
        border-radius: 4px;
        font-size: 0.75rem;
        font-family: monospace;
        background-color: #EEF2F6;
        color: #1E293B;
        border: 1px solid #CBD5E1;
        margin: 2px;
    }
    </style>
""",
    unsafe_allow_html=True,
)

# Header
st.markdown('<div class="main-header">🏛️ India eProcurement Tenders Hub</div>', unsafe_allow_html=True)
st.markdown(
    '<div class="sub-header">Automated Deep Nested Tenders Scraper, Document Downloader & Live Session Search (etenders.gov.in)</div>',
    unsafe_allow_html=True,
)


# Helper functions for data loading
@st.cache_data(ttl=5)
def load_saved_tenders_json():
    """Loads full hierarchical nested tender records from disk."""
    json_path = "extracted_tenders.json"
    if os.path.exists(json_path):
        try:
            with open(json_path, "r", encoding="utf-8") as f:
                data = json.load(f)
                if isinstance(data, list):
                    return data
        except Exception:
            pass
    return []


@st.cache_data(ttl=5)
def load_saved_tenders_df():
    """Loads flattened tenders dataframe for searching and tabular browsing."""
    csv_path = "extracted_tenders.csv"
    if os.path.exists(csv_path):
        try:
            return pd.read_csv(csv_path)
        except Exception:
            pass
    return pd.DataFrame()


def get_downloaded_tenders_info():
    """Scans the downloads/ folder and indexes tenders with downloaded documents."""
    downloads_dir = "downloads"
    info = {}
    if os.path.exists(downloads_dir):
        for entry in os.scandir(downloads_dir):
            if entry.is_dir():
                t_id = entry.name
                files = []
                for root, _, filenames in os.walk(entry.path):
                    for fn in filenames:
                        fp = os.path.join(root, fn)
                        rel_path = os.path.relpath(fp, entry.path)
                        size_kb = round(os.path.getsize(fp) / 1024, 1)
                        files.append({"filename": fn, "rel_path": rel_path, "path": fp, "size_kb": size_kb})
                info[t_id] = {
                    "path": os.path.abspath(entry.path),
                    "file_count": len(files),
                    "files": files,
                }
    return info


# Trigger automatic non-blocking background sync on startup / stale rerun
tender_sync_mgr = get_tender_sync_manager()
tender_sync_mgr.maybe_auto_sync()
tender_sync_state = tender_sync_mgr.get_status()

# Sidebar info
with st.sidebar:
    st.header("⚙️ Portal & Engine Status")
    st.markdown(f"**Target Portal:** [etenders.gov.in]({URL})")
    st.markdown(f"**AI CAPTCHA Engine:** `{AI_PROVIDER.upper()}`")
    if AI_PROVIDER == "gemini":
        st.markdown(f"**Gemini Model:** `{GEMINI_MODEL}`")

    st.divider()
    st.subheader("🔄 Auto Background Sync")
    if tender_sync_state.get("running"):
        st.info(f"⏳ {tender_sync_state.get('message', 'Syncing...')}")
        if st.button("🔄 Refresh View", use_container_width=True):
            st.rerun()
    else:
        st.caption(f"Last Sync: `{tender_sync_state.get('finished_at') or 'Ready'}`\n\n{tender_sync_state.get('message', '')}")
        if st.button("🚀 Sync New Tenders Now", use_container_width=True):
            tender_sync_mgr.trigger()
            st.toast("Background sync started for etenders.gov.in!", icon="🔄")
            st.rerun()

    st.divider()
    saved_tenders = load_saved_tenders_json()
    downloaded_info = get_downloaded_tenders_info()

    st.metric("Tenders in Local Database", len(saved_tenders))
    st.metric("Tenders with Downloaded Docs", len(downloaded_info))

    st.divider()
    st.subheader("💡 Session Expiry Guide")
    st.caption(
        "Official portal direct URLs expire within 15–20 minutes due to server session timeouts. "
        "Use the **Search by Tender ID** tab anytime to solve the CAPTCHA with AI and get a fresh live session!"
    )


# Helper function to render deep nested tender dossier
def render_tender_dossier(tender, is_expanded=False):
    t_id = tender.get("Tender ID") or tender.get("basic_details", {}).get("Tender ID", "Unknown_ID")
    title = tender.get("Title") or tender.get("work_item_details", {}).get("Title", "Untitled Tender")
    org = tender.get("Organisation Chain") or tender.get("basic_details", {}).get("Organisation Chain", "N/A")
    val = tender.get("Tender Value (INR)") or tender.get("work_item_details", {}).get("Tender Value in ₹", "N/A")
    published = tender.get("Published Date") or tender.get("critical_dates", {}).get("Published Date", "N/A")
    closing = tender.get("Closing Date") or tender.get("critical_dates", {}).get("Bid Submission End Date", "N/A")
    opening = tender.get("Opening Date") or tender.get("critical_dates", {}).get("Bid Opening Date", "N/A")
    ref_no = tender.get("Ref No") or tender.get("basic_details", {}).get("Tender Reference Number", "N/A")
    live_url = tender.get("Link") or tender.get("details_url", "")

    # Top summary card
    st.markdown(
        f"""
        <div class="tender-card">
            <span class="status-badge">Tender ID: {t_id}</span>
            <span class="status-badge badge-blue">Ref: {ref_no}</span>
            <div class="tender-title" style="margin-top:0.4rem;">{title}</div>
            <p style="margin-bottom:0.3rem;"><strong>🏛️ Organisation Chain:</strong> {org}</p>
            <p style="margin-bottom:0.3rem;">
                <strong>💰 Estimated Value:</strong> ₹{val} &nbsp;|&nbsp;
                <strong>📅 Published:</strong> {published} &nbsp;|&nbsp;
                <strong>⏰ Bid Closing:</strong> <span style="color:#DC2626; font-weight:600;">{closing}</span> &nbsp;|&nbsp;
                <strong>🔓 Bid Opening:</strong> {opening}
            </p>
        </div>
        """,
        unsafe_allow_html=True,
    )

    # Action bar
    c_btn1, c_btn2, c_btn3 = st.columns([2, 2, 2])
    with c_btn1:
        if live_url:
            st.link_button("🌐 Open Live Portal Page", live_url, use_container_width=True)
    with c_btn2:
        if live_url:
            if st.button("🚀 Re-generate Live Session", key=f"regen_{t_id}", use_container_width=True):
                with st.spinner("Generating fresh session..."):
                    res = search_tender_by_id(t_id, headless=True, launch_system_browser=True)
                    if res.get("success"):
                        st.success("Launched fresh live webpage in browser!")
                    else:
                        st.error(res.get("error", "Failed"))
    with c_btn3:
        # Check if local documents exist
        downloads_dir = os.path.join("downloads", re.sub(r'[\\/*?:"<>|]', "_", t_id))
        if os.path.exists(downloads_dir):
            st.button(f"📁 Local Docs ({len(os.listdir(downloads_dir))} files)", key=f"loc_{t_id}", disabled=True, use_container_width=True)
        else:
            if st.button("📥 Download Attached Docs", key=f"dl_act_{t_id}", use_container_width=True):
                with st.spinner(f"Downloading documents for {t_id}..."):
                    res = search_tender_by_id(t_id, headless=True, download_docs=True)
                    if res.get("success"):
                        st.success(f"Successfully downloaded attached documents into '{downloads_dir}'!")
                        st.cache_data.clear()
                        st.rerun()
                    else:
                        st.error(res.get("error", "Download failed"))

    # Nested Detail Accordions
    with st.expander("💼 Work Item & Scope Specifications", expanded=is_expanded):
        work = tender.get("work_item_details", {})
        if work:
            cw1, cw2 = st.columns(2)
            with cw1:
                st.markdown(f"**Work Title:** {work.get('Title', 'N/A')}")
                st.markdown(f"**Product Category:** `{work.get('Product Category', 'N/A')}`")
                st.markdown(f"**Sub Category:** {work.get('Sub category', 'N/A')}")
                st.markdown(f"**Contract Type:** {work.get('Contract Type', 'N/A')}")
                st.markdown(f"**Bid Validity (Days):** {work.get('Bid Validity(Days)', 'N/A')}")
                st.markdown(f"**Period of Work (Days):** {work.get('Period Of Work(Days)', 'N/A')}")
            with cw2:
                st.markdown(f"**Location:** {work.get('Location', 'N/A')}")
                st.markdown(f"**Pincode:** {work.get('Pincode', 'N/A')}")
                st.markdown(f"**Bid Opening Place:** {work.get('Bid Opening Place', 'N/A')}")
                st.markdown(f"**Pre-Bid Meeting Date:** {work.get('Pre Bid Meeting Date', 'N/A')}")
                st.markdown(f"**Pre-Bid Meeting Place:** {work.get('Pre Bid Meeting Place', 'N/A')}")
                st.markdown(f"**Should Allow NDA Tender:** {work.get('Should Allow NDA Tender', 'N/A')}")

            st.markdown(f"**Work Description:**\n> {work.get('Work Description', 'N/A')}")
            if work.get("NDA/Pre Qualification"):
                st.markdown(f"**Pre-Qualification Details:** {work.get('NDA/Pre Qualification')}")
            if work.get("Independent External Monitor/Remarks") and work.get("Independent External Monitor/Remarks") != "NA":
                st.markdown(f"**Remarks:** {work.get('Independent External Monitor/Remarks')}")
        else:
            st.info("No deep work item specifications extracted for this record yet.")

    with st.expander("📋 Basic & Contract Specifications", expanded=False):
        basic = tender.get("basic_details", {})
        if basic:
            cb1, cb2 = st.columns(2)
            with cb1:
                st.markdown(f"**Tender ID:** `{basic.get('Tender ID', t_id)}`")
                st.markdown(f"**Tender Reference Number:** {basic.get('Tender Reference Number', ref_no)}")
                st.markdown(f"**Tender Type:** `{basic.get('Tender Type', 'N/A')}`")
                st.markdown(f"**Tender Category:** `{basic.get('Tender Category', 'N/A')}`")
                st.markdown(f"**Form of Contract:** `{basic.get('Form Of Contract', 'N/A')}`")
                st.markdown(f"**No. of Covers:** `{basic.get('No. of Covers', 'N/A')}`")
                st.markdown(f"**Withdrawal Allowed:** {basic.get('Withdrawal Allowed', 'N/A')}")
            with cb2:
                st.markdown(f"**Payment Mode:** `{basic.get('Payment Mode', 'N/A')}`")
                st.markdown(f"**General Tech Evaluation Allowed:** {basic.get('General Technical Evaluation Allowed', 'N/A')}")
                st.markdown(f"**ItemWise Tech Evaluation Allowed:** {basic.get('ItemWise Technical Evaluation Allowed', 'N/A')}")
                st.markdown(f"**Is Multi Currency Allowed For BOQ:** {basic.get('Is Multi Currency Allowed For BOQ', 'N/A')}")
                st.markdown(f"**Is Multi Currency Allowed For Fee:** {basic.get('Is Multi Currency Allowed For Fee', 'N/A')}")
                st.markdown(f"**Allow Two Stage Bidding:** {basic.get('Allow Two Stage Bidding', 'N/A')}")
        else:
            st.info("No basic details available.")

    with st.expander("💰 Fee & EMD Details", expanded=False):
        fee = tender.get("tender_fee_details", {})
        emd = tender.get("emd_fee_details", {})
        cf1, cf2 = st.columns(2)
        with cf1:
            st.subheader("Tender Fee")
            st.markdown(f"**Fee in ₹:** `{fee.get('Tender Fee in ₹', '0.00')}`")
            st.markdown(f"**Fee Payable To:** {fee.get('Fee Payable To', 'Nil')}")
            st.markdown(f"**Fee Payable At:** {fee.get('Fee Payable At', 'Nil')}")
            st.markdown(f"**Exemption Allowed:** {fee.get('Tender Fee Exemption Allowed', 'No')}")
        with cf2:
            st.subheader("EMD (Earnest Money Deposit)")
            st.markdown(f"**EMD Amount in ₹:** `{emd.get('EMD Amount in ₹', '0.00')}`")
            st.markdown(f"**EMD Fee Type:** {emd.get('EMD Fee Type', 'fixed')}")
            st.markdown(f"**EMD Percentage:** {emd.get('EMD Percentage', 'NA')}")
            st.markdown(f"**EMD Payable To:** {emd.get('EMD Payable To', 'Nil')}")
            st.markdown(f"**EMD Payable At:** {emd.get('EMD Payable At', 'Nil')}")
            st.markdown(f"**EMD Exemption Allowed:** {emd.get('EMD Exemption Allowed', 'No')}")

    with st.expander("📅 Critical Dates Timeline", expanded=False):
        dates = tender.get("critical_dates", {})
        if dates:
            cd1, cd2 = st.columns(2)
            with cd1:
                st.markdown(f"**Published Date:** {dates.get('Published Date', published)}")
                st.markdown(f"**Doc Download Start:** {dates.get('Document Download / Sale Start Date', 'N/A')}")
                st.markdown(f"**Doc Download End:** {dates.get('Document Download / Sale End Date', 'N/A')}")
                st.markdown(f"**Clarification Start:** {dates.get('Clarification Start Date', 'N/A')}")
                st.markdown(f"**Clarification End:** {dates.get('Clarification End Date', 'N/A')}")
            with cd2:
                st.markdown(f"**Bid Submission Start:** {dates.get('Bid Submission Start Date', 'N/A')}")
                st.markdown(f"**Bid Submission End:** <span style='color:#DC2626; font-weight:600;'>{dates.get('Bid Submission End Date', closing)}</span>", unsafe_allow_html=True)
                st.markdown(f"**Bid Opening Date:** {dates.get('Bid Opening Date', opening)}")
        else:
            st.info("No critical dates details available.")

    with st.expander("📂 Attached Documents & Packets", expanded=False):
        nit_docs = tender.get("nit_documents", [])
        work_docs = tender.get("work_item_documents", [])
        zip_url = tender.get("zip_download_url")

        st.markdown("#### 📄 NIT Documents (Notice Inviting Tender)")
        if nit_docs:
            df_nit = pd.DataFrame(nit_docs)
            st.dataframe(df_nit, use_container_width=True, hide_index=True)
        else:
            st.caption("No NIT documents listed.")

        st.markdown("#### 📦 Work Item Documents & BOQ")
        if work_docs:
            df_work_docs = pd.DataFrame(work_docs)
            st.dataframe(df_work_docs, use_container_width=True, hide_index=True)
        else:
            st.caption("No work item documents listed.")

        if zip_url:
            st.caption(f"**Packet Zip URL:** `{zip_url}`")

        # Check local files
        safe_tid = re.sub(r'[\\/*?:"<>|]', "_", t_id)
        local_dir = os.path.join("downloads", safe_tid)
        if os.path.exists(local_dir):
            st.success(f"✅ Documents stored locally in `{os.path.abspath(local_dir)}`")
            for root, _, files in os.walk(local_dir):
                for f in files:
                    fp = os.path.join(root, f)
                    f_size = round(os.path.getsize(fp) / 1024, 1)
                    rel = os.path.relpath(fp, local_dir)
                    col_f1, col_f2 = st.columns([4, 1])
                    with col_f1:
                        st.markdown(f"📄 `{rel}` ({f_size} KB)")
                    with col_f2:
                        try:
                            with open(fp, "rb") as file_bytes:
                                st.download_button("📥 Download", file_bytes.read(), file_name=f, key=f"dl_{safe_tid}_{f}")
                        except Exception:
                            pass

    with st.expander("📑 Covers & Submission Requirements", expanded=False):
        covers = tender.get("covers", [])
        if covers:
            df_covers = pd.DataFrame(covers)
            st.dataframe(df_covers, use_container_width=True, hide_index=True)
        else:
            st.caption("No covers details specified.")

    with st.expander("🏛️ Tender Inviting Authority", expanded=False):
        auth = tender.get("tender_inviting_authority", {})
        if auth:
            st.markdown(f"**Name / Designation:** {auth.get('Name', 'N/A')}")
            st.markdown(f"**Address:**\n> {auth.get('Address', 'N/A')}")
        else:
            st.caption("No authority details extracted.")


# ==============================================================================
# TABS SETUP
# ==============================================================================
tab_search, tab_scraper, tab_database, tab_docs = st.tabs([
    "🔍 Search & Live Tender Dossier",
    "⚡ Active Tenders Scraper",
    "📊 Tender Database & Deep Search",
    "📁 Downloaded Documents Library",
])

# ==============================================================================
# TAB 1: Search by Tender ID & Live Dossier
# ==============================================================================
with tab_search:
    st.subheader("🔍 Search Tender by ID & Generate Live Official Session")
    st.write(
        "Enter any **Tender ID** below. The engine bypasses portal session expiry, "
        "solves the CAPTCHA with AI in ~2 seconds, extracts all deep nested specifications, "
        "and gives you an interactive dossier and fresh live portal link."
    )

    all_tenders_cached = load_saved_tenders_json()
    known_ids = [t.get("Tender ID") for t in all_tenders_cached if t.get("Tender ID")]

    col_s1, col_s2 = st.columns([3, 1])
    with col_s1:
        query_input = st.text_input(
            "Enter Tender ID (e.g., 2026_RBI_296994_1):",
            placeholder="Type or paste Tender ID here...",
            key="tab1_tender_id",
        )
        if known_ids:
            picked_id = st.selectbox(
                "Or choose from previously extracted records:",
                ["-- Select Tender ID --"] + list(dict.fromkeys(known_ids))[:40],
                key="tab1_picked_id",
            )
            if picked_id and picked_id != "-- Select Tender ID --" and not query_input:
                query_input = picked_id

    with col_s2:
        st.write("")
        st.write("")
        opt_auto_open = st.checkbox("Auto-open in browser", value=True)
        opt_download = st.checkbox("Download attached docs", value=False)
        btn_search = st.button("🚀 Search & Extract", type="primary", use_container_width=True)

    if btn_search:
        target = query_input.strip()
        if not target:
            st.warning("Please specify a Tender ID first.")
        else:
            log_box = st.empty()
            logs = []

            def s_log(msg):
                logs.append(msg)
                log_box.info("\n".join(logs[-4:]))

            with st.spinner(f"Querying portal for Tender ID '{target}' with AI CAPTCHA solving..."):
                res = search_tender_by_id(
                    tender_id=target,
                    headless=True,
                    launch_system_browser=opt_auto_open,
                    extract_deep=True,
                    download_docs=opt_download,
                    log_callback=s_log,
                )

            log_box.empty()

            if res.get("success"):
                tender_data = res.get("tender_data", {})
                st.success(f"✅ Found Active Tender: `{target}`")
                render_tender_dossier(tender_data, is_expanded=True)

                # Save or update in offline cache
                existing_list = load_saved_tenders_json()
                updated_list = [t for t in existing_list if t.get("Tender ID") != target]
                updated_list.insert(0, tender_data)
                save_outputs(updated_list)
                st.cache_data.clear()
            else:
                st.error(f"❌ {res.get('error', 'Search failed.')}")


# ==============================================================================
# TAB 2: Active Tenders Scraper Pipeline
# ==============================================================================
with tab_scraper:
    st.subheader("⚡ Bulk Active Tenders Scraper Pipeline")
    st.write(
        "Extract active tenders in bulk across portal pages. Solves CAPTCHAs automatically, "
        "navigates into each tender's detail page to extract all nested specifications, "
        "and optionally downloads all attached documents."
    )

    c_opt1, c_opt2, c_opt3 = st.columns([1, 1, 1])
    with c_opt1:
        scrape_mode = st.radio(
            "Extraction Limit:",
            ["Extract 5 Tenders (Quick Test)", "Extract 20 Tenders", "Custom Count", "All Tenders"],
            index=0,
        )
        if scrape_mode == "Extract 5 Tenders (Quick Test)":
            limit_n = 5
        elif scrape_mode == "Extract 20 Tenders":
            limit_n = 20
        elif scrape_mode == "Custom Count":
            limit_n = st.number_input("Number of tenders:", min_value=1, max_value=5000, value=25, step=5)
        else:
            limit_n = None

    with c_opt2:
        st.write("**Feature Configuration:**")
        cfg_deep = st.checkbox("Extract Deep Nested Specifications", value=True, help="Extracts basic specs, work scope, critical dates, fees, EMD, covers, and documents tables.")
        cfg_download_docs = st.checkbox("Download Attached Documents", value=False, help="Downloads NIT pdfs and Work Item zip packets into ./downloads/<tender_id>/.")

    with c_opt3:
        st.write("**Notifications & Execution:**")
        cfg_email = st.checkbox("Send Email Report when done", value=False)
        st.write("")
        btn_run = st.button("🚀 Start Bulk Scraping", type="primary", use_container_width=True)

    if btn_run:
        prog_bar = st.progress(0.0)
        status_box = st.empty()
        log_feed = st.empty()
        logs_list = []

        def scraper_log(msg):
            logs_list.append(msg)
            log_feed.caption("\n".join(logs_list[-5:]))

        def scraper_progress(curr, total, msg):
            if total and total > 0:
                prog_bar.progress(min(1.0, curr / total))
            status_box.info(msg)

        with st.spinner("Scraper pipeline active (AI CAPTCHA solving, pagination, and deep extraction)..."):
            results = scrape_tenders(
                limit=limit_n,
                max_pages=None,
                extract_deep=cfg_deep,
                download_docs=cfg_download_docs,
                log_callback=scraper_log,
                headless=True,
                progress_callback=scraper_progress,
            )

        log_feed.empty()
        if results:
            prog_bar.progress(1.0)
            status_box.empty()
        else:
            last_err = logs_list[-1] if logs_list else "Check logs for details."
            status_box.warning(last_err)

        if results:
            st.success(f"🎉 Scraping Complete! Successfully collected {len(results)} active tenders with deep nested specifications.")
            excel_path = save_outputs(results)
            st.cache_data.clear()

            if cfg_email:
                send_email_alert(results, excel_path)
                st.info(f"📧 Email report sent to recipient with '{excel_path}'.")

            # Metrics
            m1, m2, m3, m4 = st.columns(4)
            m1.metric("Total Listings Extracted", len(results))
            unique_orgs = len(set(t.get("Organisation Chain", "") for t in results if t.get("Organisation Chain")))
            m2.metric("Organisations Represented", unique_orgs)
            doc_count = sum(len(t.get("nit_documents", [])) + len(t.get("work_item_documents", [])) for t in results)
            m3.metric("Attached Documents Indexed", doc_count)
            m4.metric("Status", "Saved to Excel/CSV/JSON")

            # Preview
            df_preview = pd.DataFrame([flatten_tender_dict(t) for t in results])
            st.dataframe(df_preview, use_container_width=True, height=350)

            # Downloads
            cd1, cd2, cd3 = st.columns(3)
            with cd1:
                buf = io.BytesIO()
                df_preview.to_excel(buf, index=False, engine="openpyxl")
                st.download_button(
                    "📥 Download Excel (.xlsx)",
                    buf.getvalue(),
                    file_name=os.path.basename(excel_path),
                    mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                    use_container_width=True,
                )
            with cd2:
                csv_bytes = df_preview.to_csv(index=False).encode("utf-8")
                st.download_button("📥 Download Flattened CSV (.csv)", csv_bytes, file_name="extracted_tenders.csv", mime="text/csv", use_container_width=True)
            with cd3:
                json_bytes = json.dumps(results, indent=4, ensure_ascii=False).encode("utf-8")
                st.download_button("📥 Download Nested JSON (.json)", json_bytes, file_name="extracted_tenders.json", mime="application/json", use_container_width=True)
        else:
            st.error("No tenders were extracted. Check logs for details.")


# ==============================================================================
# TAB 3: Tender Database & Deep Search
# ==============================================================================
with tab_database:
    st.subheader("📊 Saved Tenders Database & Deep Specification Search")
    st.write("Browse, search, and inspect all previously extracted tenders with instant multi-field filters.")

    all_tenders = load_saved_tenders_json()
    df_saved = load_saved_tenders_df()

    if all_tenders:
        # Search & Filters Bar
        f_col1, f_col2, f_col3 = st.columns([3, 2, 2])
        with f_col1:
            search_term = st.text_input(
                "🔍 Instant Search across all fields (Title, ID, Org, Work Scope, Location, Product Category):",
                placeholder="Type any keyword to filter...",
                key="db_search_input",
            )
        with f_col2:
            org_options = ["All Organisations"] + sorted(list(set(str(t.get("Organisation Chain", "")).split("||")[0].strip() for t in all_tenders if t.get("Organisation Chain"))))
            selected_org = st.selectbox("Filter by Organisation:", org_options, key="db_filter_org")
        with f_col3:
            categories = ["All Categories"] + sorted(list(set(str(t.get("work_item_details", {}).get("Product Category", "")).strip() for t in all_tenders if t.get("work_item_details", {}).get("Product Category"))))
            selected_cat = st.selectbox("Filter by Product Category:", categories, key="db_filter_cat")

        # Filter logic
        filtered_tenders = []
        for t in all_tenders:
            # Org filter
            if selected_org != "All Organisations":
                if selected_org.lower() not in str(t.get("Organisation Chain", "")).lower():
                    continue

            # Category filter
            if selected_cat != "All Categories":
                cat = t.get("work_item_details", {}).get("Product Category", "")
                if selected_cat.lower() not in cat.lower():
                    continue

            # Text filter
            if search_term:
                st_lower = search_term.lower()
                # Search across whole serialized representation
                t_str = json.dumps(t, ensure_ascii=False).lower()
                if st_lower not in t_str:
                    continue

            filtered_tenders.append(t)

        st.caption(f"Displaying **{len(filtered_tenders)}** of **{len(all_tenders)}** saved tenders.")

        # Master Table Preview
        table_rows = []
        for idx, t in enumerate(filtered_tenders, 1):
            table_rows.append({
                "S.No": idx,
                "Tender ID": t.get("Tender ID", ""),
                "Title": t.get("Title", ""),
                "Organisation": t.get("Organisation Chain", ""),
                "Value (INR)": t.get("Tender Value (INR)", ""),
                "Category": t.get("work_item_details", {}).get("Product Category", ""),
                "Closing Date": t.get("Closing Date", ""),
                "NIT Docs": len(t.get("nit_documents", [])),
                "Work Docs": len(t.get("work_item_documents", [])),
            })
        df_display = pd.DataFrame(table_rows)
        st.dataframe(df_display, use_container_width=True, height=300)

        # Tender Inspector
        st.divider()
        st.subheader("📑 Detailed Tender Inspector")
        inspect_options = [f"{t.get('Tender ID', 'ID')} - {t.get('Title', 'Untitled')[:60]}" for t in filtered_tenders]
        if inspect_options:
            selected_inspect = st.selectbox("Select a tender to view complete nested dossier:", inspect_options, key="inspect_select")
            selected_index = inspect_options.index(selected_inspect)
            inspected_tender = filtered_tenders[selected_index]
            render_tender_dossier(inspected_tender, is_expanded=True)

        # Export filtered view
        st.divider()
        st.markdown("#### 📥 Export Filtered Results")
        ex1, ex2, ex3 = st.columns(3)
        with ex1:
            buf_exp = io.BytesIO()
            df_exp = pd.DataFrame([flatten_tender_dict(t) for t in filtered_tenders])
            df_exp.to_excel(buf_exp, index=False, engine="openpyxl")
            st.download_button("Download Filtered Excel (.xlsx)", buf_exp.getvalue(), file_name="filtered_tenders.xlsx", use_container_width=True)
        with ex2:
            csv_exp = pd.DataFrame([flatten_tender_dict(t) for t in filtered_tenders]).to_csv(index=False).encode("utf-8")
            st.download_button("Download Filtered CSV (.csv)", csv_exp, file_name="filtered_tenders.csv", use_container_width=True)
        with ex3:
            json_exp = json.dumps(filtered_tenders, indent=4, ensure_ascii=False).encode("utf-8")
            st.download_button("Download Filtered JSON (.json)", json_exp, file_name="filtered_tenders.json", use_container_width=True)

    else:
        st.info("No saved tenders found in 'extracted_tenders.json'. Run the scraper in Tab 2 or search by Tender ID in Tab 1 to populate this database!")


# ==============================================================================
# TAB 4: Downloaded Documents Library
# ==============================================================================
with tab_docs:
    st.subheader("📁 Downloaded Documents Library")
    st.write("Browse and download attached documents (NIT PDFs, BOQ spreadsheets, technical drawings) stored locally in `./downloads/`.")

    doc_info = get_downloaded_tenders_info()
    if doc_info:
        st.write(f"Found **{len(doc_info)}** tender folders with downloaded documents.")
        for tid, tdata in doc_info.items():
            with st.expander(f"📁 **{tid}** ({tdata['file_count']} files in `{tdata['path']}`)", expanded=False):
                st.markdown(f"**Storage Directory:** `{tdata['path']}`")
                for f in tdata["files"]:
                    cf1, cf2, cf3 = st.columns([4, 2, 2])
                    with cf1:
                        st.markdown(f"📄 `{f['rel_path']}`")
                    with cf2:
                        st.caption(f"{f['size_kb']} KB")
                    with cf3:
                        try:
                            with open(f["path"], "rb") as fl:
                                st.download_button("📥 Download", fl.read(), file_name=f["filename"], key=f"dl_tab4_{tid}_{f['rel_path']}")
                        except Exception:
                            pass
    else:
        st.info("No documents have been downloaded locally yet. Enable 'Download Attached Documents' in Tab 1 or Tab 2, or click 'Download Attached Docs' on any tender dossier!")
