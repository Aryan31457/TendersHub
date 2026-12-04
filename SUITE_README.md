# Tender & Procurement Automation Suite

Unified guide to hosting all **4 Streamlit applications** on `0.0.0.0`, monitoring live logs in separate terminals, and keeping tender data updated daily via **UI** or **backend / scheduled automation**.

---

## 1. Applications & Endpoints (`0.0.0.0`)

| Port | Application | Script | Local URL | LAN URL (Example) |
| :---: | :--- | :--- | :--- | :--- |
| **8501** | **Consint Opportunities Marketplace** | `master_scraper/consint_app.py` | `http://localhost:8501` | `http://192.168.1.92:8501` |
| **8502** | **India Tender Portals Hub** | `master_scraper/app.py` | `http://localhost:8502` | `http://192.168.1.92:8502` |
| **8503** | **India eProcurement Tenders Hub** | `app.py` | `http://localhost:8503` | `http://192.168.1.92:8503` |
| **8504** | **UNGM Opportunities Marketplace** | `ungm/app.py` | `http://localhost:8504` | `http://192.168.1.92:8504` |

> Replace `192.168.1.92` with your host machine's current IPv4 address if it changes (check with `ipconfig`).

---

## 2. Hosting All Apps at `0.0.0.0`

### A. Launch Each App Explicitly on `0.0.0.0`

Run each command in its own PowerShell terminal (or background job):

```powershell
# 1. Consint Opportunities Marketplace (Port 8501)
cd C:\Users\user\Desktop\Work\Automation\Tender\master_scraper
..\venv\Scripts\python.exe -m streamlit run consint_app.py --server.address 0.0.0.0 --server.port 8501 --server.headless true

# 2. India Tender Portals Hub (Port 8502)
cd C:\Users\user\Desktop\Work\Automation\Tender\master_scraper
..\venv\Scripts\python.exe -m streamlit run app.py --server.address 0.0.0.0 --server.port 8502 --server.headless true

# 3. India eProcurement Tenders Hub (Port 8503)
cd C:\Users\user\Desktop\Work\Automation\Tender
.\venv\Scripts\python.exe -m streamlit run app.py --server.address 0.0.0.0 --server.port 8503 --server.headless true

# 4. UNGM Opportunities Marketplace (Port 8504)
cd C:\Users\user\Desktop\Work\Automation\Tender\ungm
..\venv\Scripts\python.exe -m streamlit run app.py --server.address 0.0.0.0 --server.port 8504 --server.headless true
```

### B. Launch All 4 Apps with Persistent Local Log Files (Recommended)

If you want each app to write logs to `Automation\logs\` so you can tail them from any terminal:

```powershell
$root = "C:\Users\user\Desktop\Work\Automation"
New-Item -ItemType Directory -Force -Path "$root\logs" | Out-Null

Start-Process powershell -WindowStyle Minimized -ArgumentList "-NoExit -Command `"cd '$root\Master_Scraper'; .\venv\Scripts\python.exe -m streamlit run consint_app.py --server.address 0.0.0.0 --server.port 8501 --server.headless true *>> '$root\logs\consint_8501.log'`""
Start-Process powershell -WindowStyle Minimized -ArgumentList "-NoExit -Command `"cd '$root\Master_Scraper'; .\venv\Scripts\python.exe -m streamlit run app.py --server.address 0.0.0.0 --server.port 8502 --server.headless true *>> '$root\logs\master_8502.log'`""
Start-Process powershell -WindowStyle Minimized -ArgumentList "-NoExit -Command `"cd '$root\Tender'; .\venv\Scripts\python.exe -m streamlit run app.py --server.address 0.0.0.0 --server.port 8503 --server.headless true *>> '$root\logs\tender_8503.log'`""
Start-Process powershell -WindowStyle Minimized -ArgumentList "-NoExit -Command `"cd '$root\UNGM'; .\venv\Scripts\python.exe -m streamlit run app.py --server.address 0.0.0.0 --server.port 8504 --server.headless true *>> '$root\logs\ungm_8504.log'`""
```

### C. `.streamlit/config.toml` Defaults

`Master_Scraper/.streamlit/config.toml` and `UNGM/.streamlit/config.toml` already configure:

```toml
[server]
address = "0.0.0.0"
headless = true
```

`Tender/` does not have a `.streamlit/config.toml` file, so passing `--server.address 0.0.0.0 --server.headless true` on the command line (or adding `Tender/.streamlit/config.toml`) ensures `Tender/app.py` also binds to `0.0.0.0`.

### D. Verify Network & Firewall Access

1. **Confirm all 4 ports are listening on `0.0.0.0`:**
   ```powershell
   Get-NetTCPConnection -State Listen | Where-Object { $_.LocalPort -in 8501,8502,8503,8504 } | Format-Table LocalAddress, LocalPort, OwningProcess -AutoSize
   ```
2. **Check Windows Firewall (if other LAN systems cannot connect):**
   Each venv uses `C:\Users\user\AppData\Local\Programs\Python\Python310\python.exe`. If moving to another machine or if inbound traffic on `Public`/`Private` Wi-Fi is blocked, run PowerShell **as Administrator**:
   ```powershell
   New-NetFirewallRule -DisplayName "Streamlit Tender Apps (8501-8504)" -Direction Inbound -Protocol TCP -LocalPort 8501-8504 -Action Allow -Profile Any
   ```

---

## 3. Viewing Live Logs in Other Terminals

Open a new PowerShell terminal for any app and run `Get-Content ... -Wait` to stream live output:

### Current Running Session Logs

```powershell
# Port 8501 - Consint Opportunities Marketplace
Get-Content "C:\Users\user\.gemini\antigravity-cli\brain\b7e3fd45-db6f-44ce-bd08-ac074949850e\.system_generated\tasks\task-421.log" -Wait -Tail 50

# Port 8502 - India Tender Portals Hub
Get-Content "C:\Users\user\.gemini\antigravity-cli\brain\b7e3fd45-db6f-44ce-bd08-ac074949850e\.system_generated\tasks\task-422.log" -Wait -Tail 50

# Port 8503 - India eProcurement Tenders Hub
Get-Content "C:\Users\user\.gemini\antigravity-cli\brain\b7e3fd45-db6f-44ce-bd08-ac074949850e\.system_generated\tasks\task-423.log" -Wait -Tail 50

# Port 8504 - UNGM Opportunities Marketplace
Get-Content "C:\Users\user\.gemini\antigravity-cli\brain\b7e3fd45-db6f-44ce-bd08-ac074949850e\.system_generated\tasks\task-424.log" -Wait -Tail 50
```

### Daily Cron Pipeline Log

```powershell
Get-Content "C:\Users\user\Desktop\Work\Automation\Master_Scraper\daily_cron.log" -Wait -Tail 50
```

*(If you start the apps manually using Section 2B, tail `C:\Users\user\Desktop\Work\Automation\logs\consint_8501.log`, `master_8502.log`, `tender_8503.log`, and `ungm_8504.log` instead.)*

---

## 4. Keeping Data Up to Date Every Day

Each app reads from its own data store:
- **Consint Opportunities Marketplace (`8501`)** → SQLite database `Master_Scraper/consint_tenders.db`
- **India Tender Portals Hub (`8502`)** → Export JSON/CSV/XLSX files in `Master_Scraper/exports/`
- **India eProcurement Tenders Hub (`8503`)** → `Tender/extracted_tenders.json` & `Tender/extracted_tenders.csv` (refreshes automatically with `ttl=5` seconds)
- **UNGM Opportunities Marketplace (`8504`)** → `UNGM/extracted_procurements.json` & `UNGM/extracted_procurements.csv` (loaded into `st.session_state` on session start; open a fresh browser tab/session after a backend scrape)

---

### Option A: Running the Scraper from the UI

1. **Consint Opportunities Marketplace (`http://<HOST>:8501`)**
   - In the left sidebar under **Quick Portal Sync**, click **`🚀 Fetch Latest Portals`**.
   - Runs `run_all_portals_audit.run_comprehensive_audit(limit_per_portal=5)` across portals and updates `Master_Scraper/consint_tenders.db`.
   - Check portal pass/fail status and timestamps under **Portals & Health**.

2. **India Tender Portals Hub (`http://<HOST>:8502`)**
   - In the left sidebar under **Go to**, select **`⚡ Active Master Scraper`**.
   - Choose **Single Portal Extraction** or **Batch Pattern Extraction**, set the tender limit and optional **Extract Deep Specifications** / **Download Attached Documents**, and click **`🚀 Start Live Scraping`** or **`🚀 Launch Batch Extraction`**.
   - Live scraper logs stream directly in the UI, and exports are saved to `Master_Scraper/exports/`.

3. **India eProcurement Tenders Hub (`http://<HOST>:8503`)**
   - Open the **`⚡ Active Tenders Scraper`** tab.
   - Select the extraction limit (`Extract 5 Tenders`, `Extract 20 Tenders`, `Custom Count`, or `All Tenders`), configure **Extract Deep Nested Specifications**, **Download Attached Documents**, or **Send Email Report when done**, and click **`🚀 Start Bulk Scraping`**.
   - Updates `Tender/extracted_tenders.json`, `Tender/extracted_tenders.csv`, and timestamped `active_tenders_*` exports.
   - For a single tender refresh or expired portal link, use **`🔍 Search & Live Tender Dossier`** → **`🚀 Search & Extract`**.

4. **UNGM Opportunities Marketplace (`http://<HOST>:8504`)**
   - **Sidebar:** Under **Live Spider Crawler**, set **Notices to Extract**, optional **Title / Keyword**, **UN Agency**, and click **`🚀 Start Live Spider`**.
   - **Dedicated View:** Select **`🕷️ Live Spider Pop-up Crawler`** in the sidebar navigation and click **`🚀 Launch Live Spider Extraction`**.
   - **Tip for headless / remote hosting:** Uncheck **`👁️ Show Live Browser Pop-up`** if running on a server without an interactive desktop session.
   - Results are saved to `UNGM/extracted_procurements.json` and `UNGM/extracted_procurements.csv`, and immediately updated in the UI.

---

### Option B: Running & Scheduling the Daily Scraper from the Backend

#### 1. Master Scraper / Consint Marketplace Daily Pipeline (`consint_tenders.db`)

`Master_Scraper/cron_daily_pipeline.py` scans the priority portals (`PRIORITY_PORTAL_IDS` — Central CPPP, GeM, Karnataka, Maharashtra, UP, Tamil Nadu, West Bengal, Rajasthan, Kerala, ISRO, NHPC, BSNL), scores tenders against the 346 ConsInt keywords, optionally deep-parses GePNIC matches, upserts into `consint_tenders.db`, exports `daily_consint_matches_*` to `Master_Scraper/exports/`, records metrics in `cron_runs`, and logs to `Master_Scraper/daily_cron.log`.

- **Run manually once:**
  ```powershell
  cd C:\Users\user\Desktop\Work\Automation\Master_Scraper
  .\venv\Scripts\python.exe cron_daily_pipeline.py
  ```
  *(Or run `Master_Scraper\run_daily_cron.bat`.)*

- **Run a full 53-portal audit from CLI:**
  ```powershell
  cd C:\Users\user\Desktop\Work\Automation\Master_Scraper
  .\venv\Scripts\python.exe run_all_portals_audit.py
  ```

- **Run single-portal or pattern batch scrapes (`master_cli.py`, saves to `Master_Scraper/exports/`):**
  ```powershell
  cd C:\Users\user\Desktop\Work\Automation\Master_Scraper
  .\venv\Scripts\python.exe master_cli.py scrape --portal state_maharashtra --limit 10 --deep
  .\venv\Scripts\python.exe master_cli.py batch --pattern NIC_GePNIC --max-portals 5 --limit 10
  ```

- **Schedule automatically every day at 06:00 AM (Windows Task Scheduler):**
  `Master_Scraper/register_task_scheduler.ps1` registers the `ConsInt_Daily_Tender_Scraper` task pointing to `Master_Scraper/run_daily_cron.bat`:
  ```powershell
  cd C:\Users\user\Desktop\Work\Automation\Master_Scraper
  powershell -ExecutionPolicy Bypass -File .\register_task_scheduler.ps1

  # Verify or trigger immediately:
  Get-ScheduledTask -TaskName "ConsInt_Daily_Tender_Scraper"
  Start-ScheduledTask -TaskName "ConsInt_Daily_Tender_Scraper"
  ```

- **Docker Compose alternative (`Master_Scraper/docker-compose.yml`):**
  Starts both `consint-web` (port `8501`) and `consint-cron` (runs `cron_daily_pipeline.py` every 24 hours):
  ```powershell
  cd C:\Users\user\Desktop\Work\Automation\Master_Scraper
  docker compose up -d
  ```

#### 2. India eProcurement (`Tender`) Backend CLI & Daily Schedule

- **Run manually:**
  ```powershell
  cd C:\Users\user\Desktop\Work\Automation\Tender
  .\venv\Scripts\python.exe main.py --limit 25
  # Optional flags: --max-pages 3 | --no-deep | --download-docs
  ```
  This updates `Tender/extracted_tenders.json` and `Tender/extracted_tenders.csv` (and sends email alerts if configured in `Tender/.env`).

- **Schedule daily at 06:30 AM in Windows Task Scheduler:**
  ```powershell
  $action = New-ScheduledTaskAction -Execute "C:\Users\user\Desktop\Work\Automation\Tender\venv\Scripts\python.exe" -Argument "main.py --limit 25" -WorkingDirectory "C:\Users\user\Desktop\Work\Automation\Tender"
  $trigger = New-ScheduledTaskTrigger -Daily -At "06:30AM"
  $settings = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -StartWhenAvailable
  Register-ScheduledTask -TaskName "Tender_Daily_Scraper" -Action $action -Trigger $trigger -Settings $settings -Force
  ```

#### 3. UNGM (`UNGM`) Backend CLI & Daily Schedule

- **Run manually:**
  ```powershell
  cd C:\Users\user\Desktop\Work\Automation\UNGM
  .\venv\Scripts\python.exe main.py --limit 50
  # Optional flags: --max-pages 4 | --query "Health" | --agency UNDP | --no-deep | --download-docs | --email
  ```
  This updates `UNGM/extracted_procurements.json` and `UNGM/extracted_procurements.csv`.

- **Schedule daily at 07:00 AM in Windows Task Scheduler:**
  ```powershell
  $action = New-ScheduledTaskAction -Execute "C:\Users\user\Desktop\Work\Automation\UNGM\venv\Scripts\python.exe" -Argument "main.py --limit 50" -WorkingDirectory "C:\Users\user\Desktop\Work\Automation\UNGM"
  $trigger = New-ScheduledTaskTrigger -Daily -At "07:00AM"
  $settings = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -StartWhenAvailable
  Register-ScheduledTask -TaskName "UNGM_Daily_Scraper" -Action $action -Trigger $trigger -Settings $settings -Force
  ```
