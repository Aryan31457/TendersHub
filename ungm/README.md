# 🌐 UNGM (United Nations Global Marketplace) Procurement Opportunities Scraper & Intelligence Hub

An enterprise-grade automated data extraction pipeline and interactive intelligence hub for **United Nations Global Marketplace (UNGM)** procurement opportunities ([https://www.ungm.org/Public/Notice](https://www.ungm.org/Public/Notice)).

This project extracts all active procurement notices, tenders, RFPs (Requests for Proposal), EOIs (Expressions of Interest), ITBs (Invitations to Bid), and RFQs (Requests for Quotation) published across **32+ UN organizations** (including UNDP, UNICEF, WHO, FAO, IAEA, UNOPS, UN Secretariat, etc.).

Unlike the Indian eProcurement portal (`etenders.gov.in`), UNGM **does not require CAPTCHA solving**, allowing high-speed, direct, and reliable extraction of tender listings, deep nested specifications, contacts, UNSPSC classifications, and direct NIT/bidding document downloads.

---

## 🚀 Key Features

- **No CAPTCHA Required**: Direct, lightweight HTTP session management with automatic CSRF / `__RequestVerificationToken` acquisition.
- **Deep Nested Specifications Extraction**:
  - Procurement Title, Notice ID, Reference Number, UN Agency, and Permlink.
  - Notice Type (RFP, ITB, REOI, RFQ, Call for Consultants, etc.).
  - Published Date and Deadline Date/Time (including GMT timezone and expiration countdown).
  - Scope of Work / Full Tender Description text.
  - Required Supplier Registration Level (Basic, Level 1, Level 2).
  - Complete list of Beneficiary Countries and Territories.
  - Contact Persons (Full Name, Official Email Address, Phone Number).
  - UNSPSC Classification Codes & Descriptions (e.g. `72101500 - Building maintenance service`).
  - External Agency Links & Vendor Registration Portals (Quantum, Oracle Cloud, etc.).
- **Automated Document Downloader**:
  - Automatically identifies and downloads attached bidding documents, tender packets, RFPs, terms of reference, and specifications (`.pdf`, `.docx`, `.xlsx`) into organized folders: `./downloads/<notice_id>/`.
- **Multi-Format Data Exports**:
  - **Excel (`.xlsx`)**: Comprehensive flattened spreadsheet formatted for procurement analysts.
  - **CSV (`.csv`)**: Clean tabular dataset ready for database ingestion.
  - **JSON (`.json`)**: Full hierarchical nested structure preserving all arrays (documents, contacts, codes, links).
- **Interactive Streamlit Web Dashboard**:
  - Live scraper controls with progress tracking and console logs.
  - Searchable, filterable data tables (filter by Agency, Notice Type, Destination, Keyword).
  - Tabbed specification viewer for every notice.
  - One-click document downloading directly from the UI.
  - Statistical charts and agency distribution analytics.
  - Single-click live portal viewer (`webbrowser`).
- **Direct Notice Lookup**: Instant extraction of any single notice by Notice ID (CLI or UI).
- **Automated Email Notifications**: Optional executive summary dispatch with attached Excel report via SMTP.

---

## 📁 Project Architecture

```
C:\Users\user\Desktop\Work\Automation\UNGM\
│
├── config.py                 # Endpoint URLs, UN Agency mappings, and default parameters
├── scraper.py                # Core scraping engine (Session handling, Search API, pagination)
├── detail_parser.py          # Parser for deep modal specifications, contacts, UNSPSC, documents
├── doc_downloader.py         # Automated downloader for attached tender documents (PDF/DOCX/XLSX)
├── notifier.py               # Exporter for Excel, CSV, JSON and email dispatch with attachments
├── tender_search.py          # Direct lookup tool for specific UNGM Notice IDs
├── main.py                   # Command-line interface (CLI) with rich parameters
├── script.py                 # Utility helpers and offline HTML file parser
├── app.py                    # Interactive Streamlit Web Application Dashboard
├── run_app.bat               # 1-click Windows launcher for Streamlit App
├── requirements.txt          # Python dependencies
├── .env.example              # Template environment configuration
├── .env                      # Local environment configuration
└── downloads/                # Local directory where downloaded documents are saved
    └── <notice_id>/
        ├── tender_packet.pdf
        └── specification.docx
```

---

## 🛠️ Installation & Setup

### 1. Requirements
Ensure Python 3.10+ is installed.

### 2. Virtual Environment
You can use the shared virtual environment from `Automation/Tender` or create a new one:

```powershell
cd C:\Users\user\Desktop\Work\Automation\UNGM

# Optional: Create dedicated virtual environment
python -m venv venv
.\venv\Scripts\activate

# Install dependencies
pip install -r requirements.txt
```

---

## 💻 Command-Line (CLI) Usage

### 1. Quick Scrape (First 15 Notices)
```powershell
python main.py --limit 15
```

### 2. Scrape with Deep Specifications & Document Downloads
```powershell
python main.py --limit 10 --download-docs
```
*Downloads all attached NIT and specification files into `./downloads/<notice_id>/`.*

### 3. Filter by UN Agency (e.g. UNDP, UNICEF, WHO, FAO, IAEA)
```powershell
python main.py --agency UNDP --limit 20
```

### 4. Search by Keyword (e.g. Solar, IT, Medical, Vehicles)
```powershell
python main.py --query "Solar" --limit 15
```

### 5. Multi-Page Extraction (Pagination)
```powershell
python main.py --max-pages 3
```
*UNGM serves 15 notices per page. 3 pages = 45 notices.*

### 6. Brief Listings Only (Faster Execution)
```powershell
python main.py --limit 30 --no-deep
```

### 7. Direct Lookup by Notice ID
```powershell
python main.py --search-id 236081 --browser --download-docs
```

---

## 🌐 Streamlit Web Dashboard

Launch the interactive dashboard with either:

1. Double-clicking **`run_app.bat`**
2. Or running via terminal:
```powershell
streamlit run app.py
```

### Dashboard Capabilities:
- **Scraper Sidebar**: Configure Notice Limit, Agency filter, and Keyword filter; toggle Deep extraction and Document downloading; click **"🚀 Run UNGM Scraper"** to execute.
- **Procurement Table**: Real-time filtering by agency, notice type, destination, or title.
- **Deep Specifications Explorer**: Expand any notice to inspect description, contact persons (with mailto links), UNSPSC codes, and downloadable document links.
- **Download Center**: One-click download of all documents for any specific notice directly from the UI.
- **Export Formats**: Instant download of `.xlsx`, `.csv`, or `.json` datasets.
- **Analytics Tab**: Visual breakdown of tenders by UN Agency, Notice Type, and Destination country.

---

## 📊 Extracted Data Schema

| Field Name | Type | Description |
| :--- | :--- | :--- |
| `Notice ID` | String | Unique UNGM procurement identifier (e.g. `236081`) |
| `Title` | String | Official procurement title / tender description |
| `Agency` | String | UN Agency (e.g. `UNDP`, `UNICEF`, `WHO`, `FAO`, `IAEA`) |
| `Reference No` | String | Agency reference code (e.g. `UNDP-ZMB-00265`) |
| `Notice Type` | String | RFP, ITB, Request for EOI, RFQ, Pre-qualification, etc. |
| `Published Date` | String | Publication date (e.g. `29-May-2024`) |
| `Deadline Date` | String | Submission deadline with timezone (e.g. `25-Jun-2052 11:00 (GMT -4.00)`) |
| `Beneficiary Country` | String | Beneficiary country/countries (e.g. `Zambia`, `Bolivia`) |
| `Registration Level` | String | Vendor registration requirement (`Basic`, `Level 1`, `Level 2`) |
| `UNGM Permlink` | String | Permanent public URL to the notice on UNGM |
| `Description` | String | Full text of scope of work / terms of reference |
| `Contacts` | String | Formatted contact person(s): Name, Email, Phone |
| `Attached Documents Count`| Integer | Total number of downloadable document files attached |
| `Attached Document Names` | String | Semicolon-separated list of document filenames |
| `UNSPSC Codes` | String | UN Standard Products & Services codes and descriptions |
| `External Links` | String | Agency external vendor portals (Oracle Cloud, Quantum, etc.) |
| `Sustainability Criteria` | String | Sustainability standards specified for the procurement |

---

## ⚡ Comparison with India eProcurement Scraper (`Tender`)

| Feature | India eProcurement (`Tender`) | UNGM Procurement (`UNGM`) |
| :--- | :--- | :--- |
| **Target URL** | `etenders.gov.in` | `www.ungm.org` |
| **CAPTCHA Required** | Yes (AI Vision Solver + Playwright) | **None required (Direct REST / HTTP Session)** |
| **Speed** | ~10-15s per page | **~1-2s per page (10x faster)** |
| **Browser Dependency** | Requires Chromium / Playwright | **None required (Lightweight `requests` / `bs4`)** |
| **Document Downloading** | Work Item ZIP & NIT PDF | **Direct PDF, DOCX, XLSX attachments** |
| **UN Agencies** | Indian Central/State Gov Orgs | **32+ Global UN Agencies (UNDP, UNICEF, WHO...)** |
| **Classification** | Tender Category / Product Category | **International UNSPSC Standards** |
| **Interactive UI** | Streamlit Hub | **Streamlit Hub with UNGM branding & analytics** |
