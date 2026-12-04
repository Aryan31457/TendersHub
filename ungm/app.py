import glob
import io
import json
import os
import re
import html
import threading
import time
import webbrowser
import pandas as pd
import streamlit as st
from datetime import datetime
from pathlib import Path

# Add UNGM root to path
BASE_DIR = Path(__file__).resolve().parent
if str(BASE_DIR) not in os.sys.path:
    os.sys.path.insert(0, str(BASE_DIR))

from config import BASE_URL, COMMON_AGENCIES, DEFAULT_DOWNLOAD_DIR, NOTICE_TYPES, NOTICES_URL
from detail_parser import flatten_tender_dict
from doc_downloader import download_tender_documents
from notifier import save_outputs, send_email_alert
from scraper import scrape_ungm_procurements
from tender_search import search_tender_by_id
from live_crawler import crawl_ungm_live
import target_manager as tm
from ungm_matcher import UNGMKeywordMatcher

ungm_matcher = UNGMKeywordMatcher()

# Page configuration
st.set_page_config(
    page_title="UNGM Opportunities Marketplace",
    page_icon="🌐",
    layout="wide",
    initial_sidebar_state="expanded",
)

# Clean, light, minimalist UI styling
st.markdown(
    """
    <style>
    /* Global Typography & Light Scale */
    html, body, [class*="css"] {
        font-size: 16px;
        font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Helvetica, Arial, sans-serif;
        color: #1e293b;
    }

    /* Headings */
    h1 {
        font-size: 2.0rem !important;
        font-weight: 700 !important;
        color: #0f172a !important;
        margin: 0 0 6px 0 !important;
    }
    h2 {
        font-size: 1.5rem !important;
        font-weight: 600 !important;
        color: #1e293b !important;
        margin-top: 0.8rem !important;
    }
    h3 {
        font-size: 1.25rem !important;
        font-weight: 600 !important;
        color: #1e293b !important;
    }

    /* Metric Cards - Clean white with subtle border */
    div[data-testid="stMetric"] {
        background-color: #ffffff;
        border: 1px solid #e2e8f0;
        padding: 16px 20px;
        border-radius: 10px;
        box-shadow: 0 1px 3px rgba(0,0,0,0.03);
    }
    div[data-testid="stMetricLabel"] p {
        font-size: 0.95rem !important;
        font-weight: 600 !important;
        color: #64748b !important;
    }
    div[data-testid="stMetricValue"] div {
        font-size: 1.85rem !important;
        font-weight: 700 !important;
        color: #0f172a !important;
    }

    /* Clean Card Layout */
    .deal-card {
        background-color: #ffffff;
        border: 1px solid #e2e8f0;
        border-left: 4px solid #0072ce;
        border-radius: 10px;
        padding: 20px;
        margin-bottom: 16px;
        box-shadow: 0 1px 4px rgba(0,0,0,0.02);
    }
    .deal-card-target {
        border-left-color: #f59e0b !important;
        background-color: #fffdfa !important;
    }

    /* Lightweight Pills */
    .badge {
        display: inline-block;
        padding: 4px 10px;
        border-radius: 6px;
        font-weight: 600;
        font-size: 0.9rem;
        margin-right: 6px;
        margin-bottom: 4px;
        vertical-align: middle;
    }
    .badge-agency { background-color: #e0f2fe; color: #0369a1; border: 1px solid #bae6fd; font-weight: 700; }
    .badge-country { background-color: #f8fafc; color: #334155; border: 1px solid #e2e8f0; }
    .badge-value { background-color: #f0fdf4; color: #15803d; border: 1px solid #bbf7d0; font-weight: 700; }
    .badge-fee { background-color: #fefce8; color: #854d0e; border: 1px solid #fef08a; font-weight: 600; }
    .badge-date { background-color: #f8fafc; color: #334155; border: 1px solid #cbd5e1; }
    .badge-type { background-color: #f3e8ff; color: #6b21a8; border: 1px solid #e9d5ff; }
    .badge-target { background-color: #fef3c7; color: #92400e; border: 1px solid #fde68a; font-weight: 700; }
    .badge-urgent { background-color: #fee2e2; color: #b91c1c; border: 1px solid #fecaca; font-weight: 700; }
    .badge-warning { background-color: #fff7ed; color: #c2410c; border: 1px solid #fed7aa; }
    .badge-future { background-color: #f0fdf4; color: #166534; border: 1px solid #bbf7d0; }
    .badge-closed { background-color: #f1f5f9; color: #64748b; border: 1px solid #cbd5e1; }
    .badge-match { background-color: #dbeafe; color: #1e40af; border: 1px solid #bfdbfe; font-weight: 600; }

    /* Button Enhancements */
    div.stButton > button {
        font-size: 1.0rem !important;
        font-weight: 600 !important;
        padding: 0.5rem 1.2rem !important;
        border-radius: 6px !important;
    }
    div.stDownloadButton > button {
        font-size: 1.0rem !important;
        font-weight: 600 !important;
        padding: 0.5rem 1.1rem !important;
        border-radius: 6px !important;
    }

    /* Form Inputs */
    div[data-testid="stTextInput"] input {
        font-size: 1.0rem !important;
        padding: 8px 12px !important;
        border-radius: 6px !important;
    }

    /* Radio Tabs / Segmented Control */
    div[data-testid="stRadio"] div[role="radiogroup"] {
        gap: 12px;
    }
    </style>
    """,
    unsafe_allow_html=True,
)

# Match Enrichment & Helper Functions
def enrich_notice(t: dict, force: bool = False) -> dict:
    """Enriches a notice with similarity match results using UNGMKeywordMatcher."""
    if force or "is_matched" not in t:
        eval_res = ungm_matcher.evaluate_notice(t)
        t.update(eval_res)
    return t

def evaluate_ungm_match(t: dict):
    """Evaluates notice match level and returns (match_level, matched_keywords)."""
    if "match_level" not in t:
        enrich_notice(t)
    return t.get("match_level", "NONE"), t.get("matched_keywords", [])

def parse_deadline(date_str: str):
    """Parses closing date and returns (days_left, formatted_badge_label, css_class)."""
    if not date_str:
        return 999, "⏳ Check Portal", "badge-country"
    clean = re.sub(r'\s+', ' ', str(date_str).strip())
    clean = re.sub(r'\s+\d+\.\d+.*$', '', clean).strip()

    formats = [
        '%d-%b-%Y %I:%M %p', '%d-%b-%Y %H:%M', '%d-%b-%Y',
        '%d-%m-%Y %I:%M %p', '%d-%m-%Y %H:%M', '%d-%m-%Y',
        '%Y-%m-%d %H:%M:%S', '%Y-%m-%d', '%d-%B-%Y %H:%M', '%d-%B-%Y'
    ]
    dt = None
    for fmt in formats:
        try:
            dt = datetime.strptime(clean, fmt)
            break
        except ValueError:
            pass
    if not dt:
        part = clean.split()[0] if clean else ""
        for fmt in ['%d-%b-%Y', '%d-%m-%Y', '%Y-%m-%d', '%d-%B-%Y']:
            try:
                dt = datetime.strptime(part, fmt)
                break
            except ValueError:
                pass

    if dt:
        today = datetime.now()
        days_left = (dt.date() - today.date()).days
        date_label = dt.strftime('%d %b')
        if days_left < 0:
            return days_left, f"⛔ Closed ({abs(days_left)}d ago)", "badge-closed"
        elif days_left == 0:
            return days_left, "🚨 Closes Today!", "badge-urgent"
        elif days_left <= 3:
            return days_left, f"🔥 Closes in {days_left}d ({date_label})", "badge-urgent"
        elif days_left <= 7:
            return days_left, f"⚠️ {days_left}d left ({date_label})", "badge-warning"
        else:
            return days_left, f"⏳ {days_left}d left ({date_label})", "badge-future"

    return 999, f"⏳ {clean[:16]}", "badge-country"

def generate_pitch_summary(t: dict) -> str:
    """Generates clean text snippet for sales reps to copy and paste into Slack/Teams."""
    nid = t.get("Notice ID") or t.get("notice_id") or "N/A"
    agency = t.get("Agency") or "UN Agency"
    country = t.get("Beneficiary Country") or "Global"
    ntype = t.get("Notice Type") or "Tender Notice"
    val = t.get("tender_value") or t.get("estimated_value") or "Refer UN Documents"
    pub = t.get("Published Date") or t.get("published_on") or "N/A"
    closing = t.get("Deadline Date") or t.get("deadline_on") or "Check Portal"
    opening = t.get("opening_date") or "Post-Closing Evaluation"
    link = t.get("Link") or f"{BASE_URL}/Public/Notice/{nid}"
    sol = t.get("matched_solution") or "ConsInt Solutions"
    return (
        f"📌 *UN Procurement Notice:* {t.get('Title')}\n"
        f"🏛️ *Agency:* {agency} | *Type:* {ntype} | *Destination:* {country}\n"
        f"💰 *Tender Value:* {val} | 🏷️ *Tender Fee:* Free / Nil (UN Standard)\n"
        f"📅 *Published:* {pub} | ⏳ *Closing:* {closing} | 🔓 *Opening:* {opening}\n"
        f"🎯 *Target Solution:* {sol}\n"
        f"🆔 *Notice ID:* #{nid} | *Ref:* `{t.get('Reference', 'N/A')}`\n"
        f"🔗 *UNGM Link:* {link}"
    )

@st.cache_data(show_spinner=False)
def load_cached_data():
    """Loads offline cached procurements from JSON or CSV."""
    json_path = BASE_DIR / "extracted_procurements.json"
    csv_path = BASE_DIR / "extracted_procurements.csv"

    raw_data = []
    if json_path.exists():
        try:
            with open(json_path, "r", encoding="utf-8") as f:
                data = json.load(f)
                if isinstance(data, list) and len(data) > 0:
                    raw_data = data
        except Exception:
            pass

    if not raw_data and csv_path.exists():
        try:
            df = pd.read_csv(csv_path)
            raw_data = df.to_dict(orient="records")
        except Exception:
            pass

    # Enrich all records through UNGMKeywordMatcher
    return [enrich_notice(t) for t in raw_data]


class _UNGMBackgroundSync:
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
        self.status.update({"running": True, "message": "Fetching latest UNGM notices..."})
        threading.Thread(target=self._worker, daemon=True, name="UNGMBackgroundSync").start()
        return True

    def _worker(self):
        try:
            fresh = scrape_ungm_procurements(limit=30, max_pages=2, extract_deep=True, download_docs=False)
            json_path = BASE_DIR / "extracted_procurements.json"
            csv_path = BASE_DIR / "extracted_procurements.csv"

            existing = []
            if json_path.exists():
                try:
                    with open(json_path, "r", encoding="utf-8") as f:
                        data = json.load(f)
                        if isinstance(data, list):
                            existing = data
                except Exception:
                    pass

            existing_ids = {str(t.get("Notice ID") or t.get("notice_id") or "") for t in existing}
            fresh_ids = {str(t.get("Notice ID") or t.get("notice_id") or "") for t in fresh if t.get("Notice ID") or t.get("notice_id")}
            new_count = len([nid for nid in fresh_ids if nid and nid not in existing_ids])

            merged = list(fresh)
            for item in existing:
                nid = str(item.get("Notice ID") or item.get("notice_id") or "")
                if nid not in fresh_ids:
                    merged.append(item)

            if merged:
                with open(json_path, "w", encoding="utf-8") as f:
                    json.dump(merged, f, indent=4, ensure_ascii=False)
                pd.DataFrame([flatten_tender_dict(t) for t in merged]).to_csv(csv_path, index=False, encoding="utf-8")

            with self._lock:
                self.status.update({
                    "running": False,
                    "fetched": len(fresh),
                    "new_count": new_count,
                    "finished_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                    "last_epoch": time.time(),
                    "message": f"Synced {len(fresh)} notices (+{new_count} new)",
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
def get_ungm_sync_manager():
    return _UNGMBackgroundSync()


ungm_sync_mgr = get_ungm_sync_manager()
ungm_sync_mgr.maybe_auto_sync()
ungm_sync_state = ungm_sync_mgr.get_status()

# Initialize Session State & auto-refresh if background sync finished with newer data
if "tenders" not in st.session_state or st.session_state.get("ungm_sync_epoch", 0.0) < ungm_sync_state.get("last_epoch", 0.0):
    st.session_state["tenders"] = load_cached_data()
    st.session_state["ungm_sync_epoch"] = ungm_sync_state.get("last_epoch", 0.0)

if "logs" not in st.session_state:
    st.session_state["logs"] = []

tenders = st.session_state["tenders"]
target_count = tm.get_target_count()

# Calculate Counts using similarity matcher
total_notices = len(tenders)
high_matches = [t for t in tenders if t.get("is_matched")]
low_matches = [t for t in tenders if t.get("is_low_similarity")]
high_cnt = len(high_matches)
low_cnt = len(low_matches)

# Streamlined, Simple Sidebar Navigation
with st.sidebar:
    st.title("🌐 UNGM")
    st.caption("Opportunities Marketplace")
    st.markdown("---")

    nav = st.radio(
        "Navigation",
        [
            "🛍️ Opportunities Marketplace",
            f"⭐ Target Pipeline ({target_count})",
            "🔥 Closing Soon (< 7 Days)",
            "🕷️ Live Spider Pop-up Crawler",
            "🏷️ Solutions & Match Rules",
            "📊 Analytics & Distribution"
        ]
    )

    st.markdown("---")
    st.markdown("### 🔄 Auto Background Sync")
    if ungm_sync_state.get("running"):
        st.info(f"⏳ {ungm_sync_state.get('message', 'Syncing...')}")
        if st.button("🔄 Refresh Sync View", use_container_width=True):
            st.rerun()
    else:
        st.caption(f"Last Sync: `{ungm_sync_state.get('finished_at') or 'Ready'}`\n\n{ungm_sync_state.get('message', '')}")
        if st.button("🚀 Sync UNGM Notices Now", use_container_width=True):
            ungm_sync_mgr.trigger()
            st.toast("Background sync started for UNGM!", icon="🔄")
            st.rerun()

    st.markdown("---")
    st.markdown("### ⚡ Live Spider Crawler")

    # Screen Pop-up Checkbox
    show_browser_window = st.checkbox(
        "👁️ Show Live Browser Pop-up",
        value=True,
        help="Launches a real visible Chromium window on your screen so you can watch the crawler navigating UNGM, highlighting notices, and extracting specs live!"
    )

    crawl_limit = st.slider("Notices to Extract", min_value=5, max_value=60, value=15, step=5)
    crawl_query = st.text_input("Title / Keyword", placeholder="e.g. IT, Healthcare, Solar, Vehicles", key="sb_query")
    selected_agency = st.selectbox("UN Agency", ["All Agencies"] + sorted(list(COMMON_AGENCIES.keys())), key="sb_agency")
    crawl_deep = st.checkbox("Extract Deep Specs", value=True)

    if st.button("🚀 Start Live Spider", type="primary", use_container_width=True):
        st.session_state["logs"] = []
        progress_bar = st.progress(0)
        status_box = st.empty()

        def live_log(msg):
            st.session_state["logs"].append(msg)
            status_box.markdown(f"**🕷️ Spider Action:** `{msg[:90]}`")

        def live_progress(curr, total, item):
            pct = min(100, int((curr / total) * 100))
            progress_bar.progress(pct)

        with st.spinner("Connecting to UNGM..."):
            extracted = crawl_ungm_live(
                limit=int(crawl_limit),
                query=crawl_query.strip(),
                agency_name=selected_agency if selected_agency != "All Agencies" else None,
                show_browser=show_browser_window,
                extract_deep=crawl_deep,
                download_docs=False,
                log_callback=live_log,
                progress_callback=live_progress
            )

            progress_bar.progress(100)
            if extracted:
                st.session_state["tenders"] = [enrich_notice(t) for t in extracted]
                st.success(f"Extracted {len(extracted)} notices!")
                st.rerun()

# Clean, Breathable Main Header
st.markdown("""
<div style="margin-bottom: 16px;">
    <h1 style="font-size: 2.0rem; font-weight: 700; color: #0f172a; margin: 0 0 4px 0;">UNGM Opportunities Marketplace</h1>
    <p style="font-size: 1.0rem; color: #64748b; margin: 0;">Global United Nations procurement notices, automated specification extraction, and bid opportunity tracking from <b>www.ungm.org</b>.</p>
</div>
""", unsafe_allow_html=True)

# 4 Clean, High-Contrast Metric Cards
k1, k2, k3, k4 = st.columns(4)
with k1:
    st.metric("Total Notices", f"{total_notices:,}")
with k2:
    st.metric("🎯 High Match Fit", f"{high_cnt}", help="Technology, Software, AI, Healthcare & Platform bids")
with k3:
    st.metric("🔍 Potential Leads", f"{low_cnt}", help="Consulting, Advisory, Studies & Domain assessments")
with k4:
    st.metric("⭐ Target Pipeline", f"{target_count}", help="Bookmarked opportunities for bid submission")

st.markdown("---")

def render_ungm_card(t: dict, idx: int, card_type: str = "market"):
    """Renders a clean, lightweight UNGM Opportunity Card."""
    nid = str(t.get("Notice ID") or t.get("notice_id") or "N/A")
    title = t.get("Title") or t.get("title") or "Untitled Notice"
    agency = t.get("Agency") or t.get("agency") or "UN Agency"
    reference = t.get("Reference") or t.get("reference") or "N/A"
    ntype = t.get("Notice Type") or t.get("notice_type") or "Tender Notice"
    country = t.get("Beneficiary Country") or t.get("beneficiary_country") or "Global"
    published = str(t.get("Published Date") or t.get("published_on") or "N/A")
    deadline_raw = str(t.get("Deadline Date") or t.get("deadline_on") or "Check Portal")
    opening_raw = str(t.get("opening_date") or "Post-Closing Evaluation")
    val_raw = str(t.get("tender_value") or t.get("estimated_value") or "Refer UN Documents")
    fee_raw = "Free / Nil (UN Standard)"
    reg_level = t.get("registration_level") or "Basic"

    # Match Status from similarity engine
    enrich_notice(t)
    is_m = bool(t.get("is_matched"))
    is_low = bool(t.get("is_low_similarity"))
    m_level = t.get("match_level", "NONE")
    m_keywords = t.get("matched_keywords", [])
    m_solution = t.get("matched_solution", "ConsInt Solutions")
    score = t.get("relevance_score", 0)

    # Target info
    is_tgt = tm.is_target(nid)
    target_info = tm.get_target_info(nid) or {}
    tgt_stage = target_info.get("target_stage") or "⭐ Target Lead"
    tgt_notes = target_info.get("target_notes") or ""

    days_left, deadline_label, deadline_badge_cls = parse_deadline(deadline_raw)
    permlink = t.get("Link") or f"{BASE_URL}/Public/Notice/{nid}"

    card_class = "deal-card deal-card-target" if is_tgt else "deal-card"

    with st.container():
        col_main, col_action = st.columns([4.2, 1.3])

        with col_main:
            st.markdown(f"### {idx}. {title}")

            # Root Level Badges: Commercials & Schedule Dates prominently displayed
            target_badge_html = f'<span class="badge badge-target">⭐ {html.escape(tgt_stage)}</span>' if is_tgt else ''
            st.markdown(
                f'{target_badge_html}'
                f'<span class="badge badge-value">💰 <b>Tender Value / Budget:</b> {html.escape(val_raw)}</span>'
                f'<span class="badge badge-fee">🏷️ <b>Tender Fee:</b> {html.escape(fee_raw)}</span>'
                f'<span class="badge {deadline_badge_cls}">⏳ <b>Closing Date:</b> {html.escape(deadline_raw)} ({deadline_label})</span>'
                f'<span class="badge badge-date">📅 <b>Published:</b> {html.escape(published)}</span>'
                f'<span class="badge badge-date">🔓 <b>Opening:</b> {html.escape(opening_raw)}</span>'
                f'<span class="badge badge-agency">🏛️ {html.escape(agency)}</span>'
                f'<span class="badge badge-country">🌍 {html.escape(country[:30])}</span>'
                f'<span class="badge badge-type">🏷️ {html.escape(ntype)}</span>',
                unsafe_allow_html=True
            )

            st.caption(f"🆔 **Notice ID:** `#{nid}` &nbsp;|&nbsp; 🏷️ **Reference:** `{reference}`")

            # Match highlights based on similarity engine
            if is_m:
                kw_str = ", ".join(m_keywords[:4]) if m_keywords else "High Keyword Fit"
                st.markdown(f"🎯 **Target Solution:** `{m_solution}` &nbsp;|&nbsp; **Matched Keywords:** {kw_str}")
            elif is_low:
                kw_str = ", ".join(m_keywords[:4]) if m_keywords else "Potential Lead"
                st.markdown(f"🔍 **Potential Lead Keywords:** `{kw_str}`")

            if tgt_notes:
                st.info(f"📝 **Internal Note:** {tgt_notes}")

        with col_action:
            if is_m:
                st.metric("Deal Fit", f"⭐ {score}", "High Fit")
            elif is_low:
                st.metric("Lead Fit", "🔍 Lead", "Potential")

            docs_in_t = len(t.get("documents", []))
            if docs_in_t > 0:
                st.caption(f"📄 {docs_in_t} Attached Files")

            # 1-Click Target Bookmark Button
            btn_label = "⭐ In Target (Remove)" if is_tgt else "☆ Add to Target"
            btn_type = "primary" if is_tgt else "secondary"
            if st.button(btn_label, key=f"tgt_{nid}_{card_type}", type=btn_type):
                new_status = not is_tgt
                tm.set_target_status(t, new_status, stage=tgt_stage, notes=tgt_notes)
                st.toast(f"{'⭐ Added to Target!' if new_status else 'Removed from Target'}", icon="🎯")
                st.rerun()

            st.markdown(f"👉 [**🌐 Open UNGM ↗**]({permlink})")

        # Expander: Scope, Documents & Notes
        with st.expander(f"📄 View Scope of Work, Documents & CRM Strategy (#{nid})", expanded=False):
            # CRM Section
            crm1, crm2, crm3 = st.columns([1.5, 3, 1])
            with crm1:
                stages = ["⭐ Target Lead", "🔍 Evaluating Scope", "📝 Bid in Preparation", "📤 Bid Submitted", "⏸️ On Hold / Dropped"]
                default_idx = stages.index(tgt_stage) if tgt_stage in stages else 0
                chosen_stage = st.selectbox("Pipeline Stage", stages, index=default_idx, key=f"stg_{nid}_{card_type}")
            with crm2:
                notes_val = st.text_input("Internal Strategy Notes", value=tgt_notes, key=f"note_{nid}_{card_type}", placeholder="e.g. Local partner confirmed, EOI due Dec 12...")
            with crm3:
                st.write("")
                st.write("")
                if st.button("💾 Save", key=f"save_{nid}_{card_type}"):
                    tm.set_target_status(t, is_target_status=True, stage=chosen_stage, notes=notes_val)
                    st.toast("Pipeline updated!", icon="✅")
                    st.rerun()

            st.markdown("---")
            st.markdown("##### 📋 Quick Pitch (Copy & Share to Slack/Teams)")
            st.code(generate_pitch_summary(t), language="markdown")

            st.markdown("---")

            # Scope & Documents
            tab_scope, tab_docs, tab_contacts = st.tabs(["📝 Scope of Work", "📂 Attached Documents", "👥 Contacts"])
            with tab_scope:
                desc = t.get("description")
                if desc:
                    st.info(desc)
                else:
                    st.caption("No scope text cached. Run live spider to extract full modal specifications.")
            with tab_docs:
                docs = t.get("documents", [])
                if docs:
                    for d in docs:
                        st.markdown(f"• [{d.get('filename', 'Document')}]({d.get('download_url', permlink)})")
                    if st.button(f"📥 Download Attached Documents (#{nid})", key=f"dl_{nid}_{card_type}"):
                        with st.spinner("Downloading files..."):
                            dl_files = download_tender_documents(t)
                            st.success(f"Downloaded {len(dl_files)} files to ./downloads/{nid}/!")
                else:
                    st.caption("No attached files listed.")
            with tab_contacts:
                contacts = t.get("contacts", [])
                if contacts:
                    for c in contacts:
                        c_name = f"{c.get('first_name', '')} {c.get('surname', '')}".strip() or "Procurement Officer"
                        st.write(f"**👤 {c_name}** | ✉️ [{c.get('email', '')}](mailto:{c.get('email', '')})")
                else:
                    st.caption("No contacts listed.")

        st.markdown("---")

def render_export_buttons(data_list: list, filename_prefix: str):
    """Renders clean export buttons."""
    if not data_list:
        return
    st.markdown("#### 📥 Export UNGM Opportunities")
    c1, c2, c3 = st.columns(3)
    flattened = [flatten_tender_dict(t) for t in data_list]
    df_exp = pd.DataFrame(flattened)
    with c1:
        st.download_button("📥 Download as CSV", df_exp.to_csv(index=False).encode('utf-8'), f"{filename_prefix}.csv", "text/csv")
    with c2:
        import io
        excel_buffer = io.BytesIO()
        df_exp.to_excel(excel_buffer, index=False, engine='openpyxl')
        st.download_button("📊 Download as Excel (.xlsx)", excel_buffer.getvalue(), f"{filename_prefix}.xlsx", "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
    with c3:
        st.download_button("📋 Download as JSON", json.dumps(data_list, indent=2).encode('utf-8'), f"{filename_prefix}.json", "application/json")


# VIEW 1: UNIFIED OPPORTUNITIES MARKETPLACE (INTEGRATED ALL, HIGH MATCH & LOW MATCH)
if nav == "🛍️ Opportunities Marketplace":
    st.markdown("### 🛍️ Opportunities Feed")

    # INTEGRATED SEGMENTED CONTROL AT TOP
    seg_labels = {
        "all": f"All Opportunities ({total_notices:,})",
        "high": f"🎯 High Match ({high_cnt})",
        "low": f"🔍 Potential Leads ({low_cnt})",
        "target": f"⭐ Target Pipeline ({target_count})",
    }
    seg_choice = st.radio(
        "Opportunity Segment",
        ["all", "high", "low", "target"],
        format_func=lambda k: seg_labels[k],
        horizontal=True,
        key="ungm_marketplace_segment",
    )

    # Clean Filter Bar
    f1, f2, f3, f4 = st.columns([2.3, 1.3, 1.2, 1.2])
    with f1:
        search_kw = st.text_input("Search UN opportunities", placeholder="Search title, agency, destination, or keyword...", label_visibility="collapsed")
    with f2:
        solutions_list = ["All Solutions", "Healthcare (CIPHR)", "Claims AI (ConsintIQ)", "Fraud & Risk (ConsintRisk)", "Digital Platforms & IT", "Agentic AI & Analytics"]
        sel_sol = st.selectbox("Solution", solutions_list, label_visibility="collapsed")
    with f3:
        agencies_list = sorted(list(set(t.get("Agency", "") for t in tenders if t.get("Agency"))))
        sel_ag = st.selectbox("Agency", ["All Agencies"] + agencies_list, label_visibility="collapsed")
    with f4:
        sort_opt = st.selectbox("Sort", ["⏳ Closing Soonest", "⭐ Match Fit", "📅 Newest Published", "🏛️ Agency Name", "🌍 Destination"], label_visibility="collapsed")

    # Filter by Segment
    if seg_choice == "high":
        display_tenders = [t for t in tenders if t.get("is_matched")]
    elif seg_choice == "low":
        display_tenders = [t for t in tenders if t.get("is_low_similarity")]
    elif seg_choice == "target":
        display_tenders = tm.get_target_list()
    else:
        display_tenders = tenders

    # Solution Filter
    if sel_sol != "All Solutions":
        sol_tag = sel_sol.split("(")[-1].replace(")", "").strip().lower()
        display_tenders = [
            t for t in display_tenders
            if sol_tag in str(t.get("matched_solution", "")).lower()
            or any(sol_tag in kw.lower() for kw in t.get("matched_keywords", []))
        ]

    # Keyword Filter
    if search_kw:
        sk = search_kw.lower()
        display_tenders = [
            t for t in display_tenders
            if sk in str(t.get("Title", "")).lower()
            or sk in str(t.get("Agency", "")).lower()
            or sk in str(t.get("Beneficiary Country", "")).lower()
            or sk in str(t.get("Reference", "")).lower()
            or sk in str(t.get("Notice ID", "")).lower()
            or sk in str(t.get("description", "")).lower()
            or sk in str(t.get("matched_solution", "")).lower()
            or any(sk in kw.lower() for kw in t.get("matched_keywords", []))
        ]

    # Agency Filter
    if sel_ag != "All Agencies":
        display_tenders = [t for t in display_tenders if t.get("Agency") == sel_ag]

    # Sorting
    if sort_opt == "⏳ Closing Soonest":
        display_tenders.sort(key=lambda x: parse_deadline(x.get("Deadline Date", ""))[0])
    elif sort_opt == "⭐ Match Fit":
        display_tenders.sort(key=lambda x: x.get("relevance_score", 0), reverse=True)
    elif sort_opt == "📅 Newest Published":
        display_tenders.sort(key=lambda x: str(x.get("Published Date", "")), reverse=True)
    elif sort_opt == "🏛️ Agency Name":
        display_tenders.sort(key=lambda x: str(x.get("Agency", "")))
    elif sort_opt == "🌍 Destination":
        display_tenders.sort(key=lambda x: str(x.get("Beneficiary Country", "")))

    page_size = 25
    total_disp = len(display_tenders)
    total_pgs = max(1, (total_disp + page_size - 1) // page_size)
    pg_key = f"ungm_page_{seg_choice}"
    if pg_key not in st.session_state:
        st.session_state[pg_key] = 1
    curr_pg = min(max(1, int(st.session_state[pg_key])), total_pgs)

    uc1, uc2 = st.columns([3, 1.5])
    with uc1:
        st.caption(f"Showing **{total_disp}** opportunities (Page **{curr_pg}** of **{total_pgs}**)")
    with uc2:
        if total_pgs > 1:
            curr_pg = st.number_input(
                "Page",
                min_value=1,
                max_value=total_pgs,
                value=curr_pg,
                step=1,
                key=f"ungm_pg_input_{seg_choice}",
                label_visibility="collapsed",
            )
            st.session_state[pg_key] = curr_pg

    if not display_tenders:
        st.info("No UNGM procurement notices match your current segment or search filters.")
    else:
        start_i = (curr_pg - 1) * page_size
        for idx, t in enumerate(display_tenders[start_i:start_i + page_size], start_i + 1):
            render_ungm_card(t, idx, card_type="marketplace")
        render_export_buttons(display_tenders, "ungm_marketplace_opportunities")

# VIEW 2: DEDICATED TARGET PIPELINE (CRM VIEW)
elif nav.startswith("⭐ Target Pipeline"):
    st.subheader("⭐ Target Pipeline & CRM")
    st.markdown("Your active sales pipeline of bookmarked United Nations tenders categorized by deal stage.")

    target_list = tm.get_target_list()

    stg_counts = {"⭐ Target Lead": 0, "🔍 Evaluating Scope": 0, "📝 Bid in Preparation": 0, "📤 Bid Submitted": 0, "⏸️ On Hold / Dropped": 0}
    for t in target_list:
        s = t.get("target_stage") or "⭐ Target Lead"
        stg_counts[s] = stg_counts.get(s, 0) + 1

    p1, p2, p3, p4, p5 = st.columns(5)
    p1.metric("Total in Pipeline", len(target_list))
    p2.metric("⭐ Leads", stg_counts.get("⭐ Target Lead", 0))
    p3.metric("🔍 Evaluating", stg_counts.get("🔍 Evaluating Scope", 0))
    p4.metric("📝 In Preparation", stg_counts.get("📝 Bid in Preparation", 0))
    p5.metric("📤 Submitted", stg_counts.get("📤 Bid Submitted", 0))

    st.markdown("---")

    pipe_f1, pipe_f2 = st.columns([2.5, 1.5])
    with pipe_f1:
        pipe_search = st.text_input("Search Target Pipeline...", "", placeholder="Search title, agency, notes, or ID...")
    with pipe_f2:
        pipe_stg = st.selectbox("Stage", ["All Stages"] + list(stg_counts.keys()))

    if pipe_search:
        ps = pipe_search.lower()
        target_list = [
            t for t in target_list
            if ps in str(t.get("Title", "")).lower()
            or ps in str(t.get("Agency", "")).lower()
            or ps in str(t.get("target_notes", "")).lower()
            or ps in str(t.get("Notice ID", "")).lower()
        ]
    if pipe_stg != "All Stages":
        target_list = [t for t in target_list if (t.get("target_stage") or "⭐ Target Lead") == pipe_stg]

    st.caption(f"Showing **{len(target_list)}** target opportunities")

    if not target_list:
        st.info("No tenders in this target stage. Bookmark tenders from the Marketplace to track them here!")
    else:
        for idx, t in enumerate(target_list, 1):
            render_ungm_card(t, idx, card_type="pipeline")
        render_export_buttons(target_list, "ungm_target_pipeline")

# VIEW 3: URGENT CLOSING SOON (< 7 DAYS)
elif nav == "🔥 Closing Soon (< 7 Days)":
    st.subheader("🔥 Urgent: UN Bids Closing Within 7 Days")
    st.markdown("High-priority procurement notices requiring immediate proposal qualification and bid submission.")

    urgent_list = [t for t in tenders if 0 <= parse_deadline(t.get("Deadline Date", ""))[0] <= 7]
    urgent_list.sort(key=lambda x: parse_deadline(x.get("Deadline Date", ""))[0])

    st.caption(f"Found **{len(urgent_list)}** UN opportunities closing in the next 7 days")

    if not urgent_list:
        st.success("🎉 No active UN procurement notices are closing within the next 7 days. Your bid schedule is clear!")
    else:
        for idx, t in enumerate(urgent_list, 1):
            render_ungm_card(t, idx, card_type="urgent")
        render_export_buttons(urgent_list, "ungm_urgent_closing_soon")

# VIEW 4: LIVE SPIDER CRAWLER
elif nav == "🕷️ Live Spider Pop-up Crawler":
    st.subheader("🕷️ Live UNGM Spider Crawler & Pop-up Extractor")
    st.markdown("Run automated extraction directly against **www.ungm.org** with a live screen pop-up of the crawler in action.")

    c1, c2 = st.columns(2)
    with c1:
        sp_limit = st.slider("Notices to Extract", 5, 60, 20, step=5)
        sp_query = st.text_input("Title / Keyword Filter", "", placeholder="e.g. IT, Healthcare, Vehicles, Solar")
    with c2:
        sp_agency = st.selectbox("Filter Agency", ["All Agencies"] + sorted(list(COMMON_AGENCIES.keys())))
        sp_popup = st.checkbox("👁️ Show Live Browser Window (Pop-up on Desktop Screen)", value=True, help="Opens a real visible Chromium browser window so you can watch the crawler navigating UNGM, highlighting rows, and extracting notices.")

    if st.button("🚀 Launch Live Spider Extraction", type="primary", use_container_width=True):
        st.session_state["logs"] = []
        p_bar = st.progress(0)
        stat_text = st.empty()

        def sp_log(msg):
            st.session_state["logs"].append(msg)
            stat_text.markdown(f"**🕷️ Spider Action:** `{msg[:95]}`")

        def sp_prog(curr, tot, item):
            pct = min(100, int((curr / tot) * 100))
            p_bar.progress(pct)

        with st.spinner("Spider running..."):
            res = crawl_ungm_live(
                limit=int(sp_limit),
                query=sp_query.strip(),
                agency_name=sp_agency if sp_agency != "All Agencies" else None,
                show_browser=sp_popup,
                extract_deep=True,
                download_docs=False,
                log_callback=sp_log,
                progress_callback=sp_prog
            )
            p_bar.progress(100)
            if res:
                st.session_state["tenders"] = [enrich_notice(t) for t in res]
                st.success(f"Crawling complete! Extracted {len(res)} procurement notices.")
                st.rerun()

    if st.session_state["logs"]:
        with st.expander("📜 Live Execution Console Log", expanded=True):
            st.text_area("Console", "\n".join(st.session_state["logs"]), height=220)

# VIEW 5: SOLUTIONS & MATCH RULES / KEYWORD KNOWLEDGE BASE
elif nav == "🏷️ Solutions & Match Rules":
    ungm_matcher.reload_rules()
    st.subheader("🏷️ UNGM Keyword Knowledge Base & Match Taxonomy")
    st.markdown("Manage and inspect the live keyword rules, similarity matching engine, and negative suppression filters driving UNGM qualification.")

    if st.session_state.get("ungm_kb_flash"):
        st.success(st.session_state.pop("ungm_kb_flash"))

    with st.expander("➕ Add Keyword to UNGM Knowledge Base", expanded=True):
        with st.form("ungm_add_kw_form", clear_on_submit=True):
            u1, u2, u3 = st.columns([2.2, 1.3, 1.8])
            with u1:
                u_kw = st.text_input("Target Keyword or Phrase *", placeholder="e.g. Digital Health Platform, FHIR Integration")
            with u2:
                u_acr = st.text_input("Acronym / Short Tag", placeholder="e.g. FHIR")
            with u3:
                u_prod = st.selectbox(
                    "Target Product / Solution",
                    [
                        "🏥 CIPHR (Healthcare IT)",
                        "📑 ConsintIQ (Claims Automation)",
                        "🛡️ ConsintRisk (Fraud & Risk)",
                        "📄 DocInsight (Document AI)",
                        "🤖 Agentic AI & Analytics",
                        "💻 Digital Platforms & IT",
                    ]
                )
            u4, u5 = st.columns([1.2, 1.8])
            with u4:
                u_tier = st.selectbox("Priority Tier", [1, 2, 3], index=0)
            with u5:
                u_is_acr = st.checkbox("Exact Case-Sensitive Acronym Match", value=False)

            if st.form_submit_button("➕ Add Keyword & Re-evaluate Notices", type="primary"):
                if not u_kw.strip():
                    st.error("Please enter a keyword or phrase.")
                else:
                    ungm_matcher.add_custom_keyword(
                        keyword=u_kw,
                        acronym=u_acr,
                        product=u_prod,
                        tier=int(u_tier),
                        is_acronym=u_is_acr,
                    )
                    st.session_state["tenders"] = [enrich_notice(dict(t), force=True) for t in st.session_state.get("tenders", [])]
                    st.session_state["ungm_kb_flash"] = f"Keyword '{u_kw.strip()}' added to UNGM Knowledge Base and notices re-evaluated!"
                    st.rerun()

    c_m1, c_m2 = st.columns(2)
    with c_m1:
        st.info(
            "**🎯 High Match Criteria (Strict Qualification):**\n\n"
            "• RapidFuzz multi-token phrase similarity $\\ge 82\\%$\n"
            "• Strict token coverage enforcement (minimum 75% of key phrases must align)\n"
            "• Exact case-aware acronym matching for `LIMS`, `HMIS`, `HIMS`, `PACS`, `AI`\n"
            "• Automatic exclusion of non-relevant tenders (civil construction, food rations, animal vaccines, vehicle leasing, facility cleaning)"
        )
    with c_m2:
        st.info(
            "**🔍 Potential Leads (Exploratory / Domain Match):**\n\n"
            "• Identifies advisory, evaluation, technical assistance, assessment studies, and imaging hardware\n"
            "• Keeps sales team informed of secondary procurement opportunities without cluttering the High Match feed"
        )

    st.markdown("#### 📋 Updated UNGM Keyword Knowledge Base")
    uk1, uk2 = st.columns([2.2, 1.2])
    with uk1:
        uk_search = st.text_input("Filter UNGM keywords", "", placeholder="Search keyword, acronym, or product...", label_visibility="collapsed")
    with uk2:
        uk_src = st.selectbox("Source Filter", ["All Sources", "Custom Only", "Built-in Only"], label_visibility="collapsed")

    rules_data = []
    for idx, r in enumerate(ungm_matcher.rules, 1):
        src = r.get("source", "Built-in")
        if uk_src == "Custom Only" and src != "Custom":
            continue
        if uk_src == "Built-in Only" and src != "Built-in":
            continue
        if uk_search:
            uq = uk_search.lower()
            if uq not in r["keyword"].lower() and uq not in str(r.get("acronym", "")).lower() and uq not in r["product"].lower():
                continue
        rules_data.append({
            "#": idx,
            "Target Keyword / Phrase": r["keyword"],
            "Acronym / Tag": r.get("acronym", "-"),
            "Target Product": r["product"],
            "Priority": f"Tier {r.get('tier', 1)}",
            "Matching Mode": "Acronym (Exact)" if r.get("is_acronym") else "Phrase Similarity (>=82%)",
            "Source": src,
        })
    st.caption(f"Showing **{len(rules_data)}** of **{len(ungm_matcher.rules)}** UNGM Knowledge Base rules.")
    st.dataframe(pd.DataFrame(rules_data), use_container_width=True, hide_index=True)

    custom_ungm = ungm_matcher.load_custom_keywords()
    if custom_ungm:
        with st.expander(f"Manage Custom UNGM Keywords ({len(custom_ungm)})", expanded=False):
            del_kw = st.selectbox("Select custom keyword to remove", [c["keyword"] for c in custom_ungm])
            if st.button("🗑️ Remove Custom UNGM Keyword"):
                if ungm_matcher.remove_custom_keyword(del_kw):
                    st.session_state["tenders"] = [enrich_notice(dict(t), force=True) for t in st.session_state.get("tenders", [])]
                    st.session_state["ungm_kb_flash"] = f"Removed '{del_kw}' from UNGM Knowledge Base."
                    st.rerun()

    with st.expander("🛡️ Negative Suppression Filters (Excluded False Positives)", expanded=False):
        st.markdown(
            "To keep sales feeds 100% clean, tenders matching these non-IT goods/services patterns are automatically excluded from High Match:\n\n"
            "- **Civil & Infrastructure:** Building maintenance, masonry, painting, plumbing, drainage, asphalt, road repairs\n"
            "- **Food & Provisions:** Denrees alimentaires, food rations, canteen catering, agricultural seeds\n"
            "- **Veterinary & Agro:** Animal vaccines (CBPP, CCPP), aquaculture, tractors\n"
            "- **Logistics & Transport:** Ground handling, passenger transport, vehicle hire, taxi services\n"
            "- **Events & Physical Facilities:** Event project management, tentage, furniture, physical security guards, janitorial/laundry"
        )

# VIEW 6: ANALYTICS & DISTRIBUTION
elif nav == "📊 Analytics & Distribution":
    st.subheader("📊 UN Procurement Analytics & Agency Breakdown")
    st.markdown("Visual distribution of active procurement opportunities across UN agencies, procurement types, and destination countries.")

    if not tenders:
        st.info("No data available for analytics.")
    else:
        ch1, ch2 = st.columns(2)
        with ch1:
            st.markdown("##### Notices by UN Agency")
            ag_counts = pd.Series([t.get("Agency", "Unknown") for t in tenders if t.get("Agency")]).value_counts().head(10)
            st.bar_chart(ag_counts)

        with ch2:
            st.markdown("##### Notices by Procurement Type")
            type_counts = pd.Series([t.get("Notice Type", "Other") for t in tenders if t.get("Notice Type")]).value_counts()
            st.bar_chart(type_counts)

        st.markdown("##### Top 10 Beneficiary Destination Countries")
        ctry_counts = pd.Series([t.get("Beneficiary Country", "Global") for t in tenders if t.get("Beneficiary Country")]).value_counts().head(10)
        st.bar_chart(ctry_counts)
