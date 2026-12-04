# 🏛️ India Tender Portals: Master Data Scraper Hub

A unified, multi-pattern, AI-powered automated tender scraping engine and interactive Streamlit web dashboard covering **all 53 Indian Central, State, and PSU e-Procurement Portals** listed in `Master/India_Tender_Portals.xlsx`.

---

## 🎯 Architecture & Pattern Classification

All 53 tender portals from the Excel workbook (`Central`, `States and UTs`, and `other`) have been probed, categorized, and connected to specialized modular adapters:

| Architectural Pattern | Portal Count | % Coverage | Tech Stack & Core Mechanisms | Target Portals |
|---|:---:|:---:|---|---|
| **1. NIC GePNIC** | **39** | **73.6%** | Apache Tapestry (`/nicgep/app`, `/eprocure/app`), AI Vision CAPTCHA solving, standardized list & deep specifications schema. | Central CPPP, Defence, Coal India, IOCL, NTPC, BHEL, BEL, SAIL + 31 States/UTs (UP, Maharashtra, WB, TN, Kerala, Odisha, Rajasthan, Punjab, Haryana, etc.) |
| **2. C1 India / Nextenders / Vayamtech** | **4** | **7.5%** | Enterprise state procurement engines with dynamic token session handling. | Andhra Pradesh, Telangana, Bihar eProc 2.0, Gujarat nProcure |
| **3. State Digital Platform (KPPP)** | **1** | **1.9%** | Modern Angular SPA with Spring Boot public JSON REST APIs. | Karnataka (`kppp.karnataka.gov.in`) |
| **4. Central Marketplace (GeM)** | **1** | **1.9%** | Government e-Marketplace BidPlus public search API. | Central GeM (`gem.gov.in`) |
| **5. Indian Railways (IREPS)** | **1** | **1.9%** | CRIS Java Web portal with zone-wise and department-wise public tenders. | Indian Railways (`ireps.gov.in`) |
| **6. Specialized PSU Portals** | **7** | **13.2%** | Dedicated public tender listing and notice repositories. | ISRO, NHPC, BSNL, GAIL, ONGC, PowerGrid, MSTC |

---

## ✨ Key Capabilities

1. **Universal Portal Registry (`core/registry.py`)**
   - Automatically loads and parses `India_Tender_Portals.xlsx`.
   - Assigns unique slug IDs, normalizes URLs, maps active endpoints, and classifies portals into patterns.
   - Provides instant search by State, Department, PSU, or URL keyword.

2. **Master GePNIC Engine (`adapters/gepnic.py`)**
   - Covers **39 distinct portals** using a single standardized engine.
   - Powered by Playwright headless automation.
   - **Zero-Friction AI CAPTCHA Solving**: Automatically queries Gemini (`gemini-3-flash-preview` / `gemini-3.8-flash`) or Alibaba Qwen (`qwen-vl-max`) Vision-Language Models to solve distorted case-sensitive codes in ~2 seconds.
   - Automated multi-page pagination (`a#loadNext`) and deduplication by Tender ID.
   - Optional deep nested specification extraction (Covers, Fee Details, EMD, Work Scope, Critical Dates).
   - Attached NIT PDF & BOQ package document downloader.

3. **Multi-Format Export Engine (`exports/`)**
   - Simultaneously outputs structured **Excel (`.xlsx`)**, **CSV (`.csv`)**, and full hierarchical **JSON (`.json`)** dossiers.

4. **Rich Dual Interfaces**:
   - **CLI (`master_cli.py`)**: For automated scheduling, scripts, and headless batch execution.
   - **Streamlit Web UI (`app.py`)**: For interactive exploration, single or batch scraping, live log streaming, and deep dossier inspection.

---

## 🚀 Quick Start Guide

### 1. Launch the Streamlit Web UI (One-Click)
Double-click `run_master.bat` or run:
```powershell
# From C:\Users\user\Desktop\Work\Automation\Master_Scraper
..\Tender\venv\Scripts\python.exe -m streamlit run app.py
```

### 2. Command-Line Interface (CLI) Examples

#### List all 53 portals with their patterns
```powershell
..\Tender\venv\Scripts\python.exe master_cli.py list
```

#### View pattern distribution summary
```powershell
..\Tender\venv\Scripts\python.exe master_cli.py patterns
```

#### Search for portals by keyword
```powershell
..\Tender\venv\Scripts\python.exe master_cli.py search maharashtra
..\Tender\venv\Scripts\python.exe master_cli.py search railway
```

#### Scrape active tenders from any portal
```powershell
# Scrape 10 tenders from Maharashtra GePNIC
..\Tender\venv\Scripts\python.exe master_cli.py scrape --portal state_maharashtra --limit 10

# Scrape 10 tenders from Uttar Pradesh GePNIC
..\Tender\venv\Scripts\python.exe master_cli.py scrape --portal state_uttar_pradesh --limit 10

# Scrape with deep nested specifications
..\Tender\venv\Scripts\python.exe master_cli.py scrape --portal state_maharashtra --limit 5 --deep

# Scrape PSU notices (e.g. NHPC, ISRO)
..\Tender\venv\Scripts\python.exe master_cli.py scrape --portal central_psu_nhpc --limit 5
```

#### Batch scrape top portals of an architectural pattern
```powershell
# Batch scrape 3 GePNIC portals (5 tenders each)
..\Tender\venv\Scripts\python.exe master_cli.py batch --pattern NIC_GePNIC --max-portals 3 --limit 5
```

---

## 📁 Project Directory Structure

```text
Master_Scraper/
├── app.py                   # Streamlit Interactive Web Dashboard
├── master_cli.py            # CLI entry point for all operations
├── master_scraper.py        # Central scraping orchestrator & exporter
├── config.py                # Environment & settings loader
├── run_master.bat           # One-click Windows batch launcher
├── .env                     # API keys & configuration
├── core/
│   ├── registry.py          # Portal catalog & pattern classifier
│   ├── captcha.py           # Gemini & Qwen Vision AI CAPTCHA solver
│   ├── parser.py            # Generic HTML table and deep specification parser
│   └── models.py            # Standardized schema & data flattener
├── adapters/
│   ├── base.py              # Abstract Base Adapter class
│   ├── gepnic.py            # Generic Master GePNIC adapter (39 portals)
│   ├── kppp.py              # Karnataka KPPP JSON API adapter
│   ├── gem.py               # GeM BidPlus marketplace adapter
│   ├── nextenders.py        # AP, Telangana, Bihar, Gujarat adapter
│   └── psu.py               # ISRO, NHPC, BSNL, GAIL adapters
├── downloads/               # Attached NIT documents and BOQ packets
└── exports/                 # Generated timestamped CSV, Excel, and JSON files
```
