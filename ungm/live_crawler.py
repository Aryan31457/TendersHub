import os
import re
import time
from bs4 import BeautifulSoup
from config import BASE_URL, NOTICES_URL, POPUP_URL, DEFAULT_DOWNLOAD_DIR
from detail_parser import clean_text, parse_tender_detail_page, parse_unspsc_html
from doc_downloader import download_tender_documents
from notifier import save_outputs
from scraper import scrape_ungm_procurements

def crawl_ungm_live(
    limit=15,
    query="",
    agency_name=None,
    show_browser=True,
    extract_deep=True,
    download_docs=False,
    download_dir=None,
    log_callback=None,
    progress_callback=None
):
    """
    Crawls UNGM with a live visible or headless Playwright browser.
    When show_browser=True, pops up an actual visible Chromium window on the user's screen
    so the user can watch the crawler navigating, highlighting rows, and extracting notices.

    Args:
        limit (int): Maximum number of notices to extract.
        query (str): Keyword or procurement title.
        agency_name (str): UN Agency name to filter by.
        show_browser (bool): Whether to pop up a visible browser window on screen.
        extract_deep (bool): Whether to click each notice and extract deep specifications & docs.
        download_docs (bool): Whether to download attached documents.
        download_dir (str): Destination directory for downloads.
        log_callback (callable): Function to receive log message strings.
        progress_callback (callable): Function called as progress_callback(current_count, total_count, tender_item).

    Returns:
        list of dict: Extracted tender dictionaries.
    """
    def log(msg):
        if log_callback:
            log_callback(msg)
        print(f"[UNGM_LIVE_CRAWLER] {msg}")

    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        log("Playwright not installed. Falling back to background API scraper...")
        return scrape_ungm_procurements(
            limit=limit,
            query=query,
            extract_deep=extract_deep,
            download_docs=download_docs,
            log_callback=log_callback
        )

    all_tenders = []
    seen_ids = set()

    try:
        with sync_playwright() as p:
            log(f"Launching {'Live Visible Pop-up' if show_browser else 'Headless'} Chromium Browser...")
            browser = p.chromium.launch(
                headless=not show_browser,
                args=[
                    '--disable-blink-features=AutomationControlled',
                    '--no-sandbox',
                    '--window-size=1280,850',
                    '--window-position=60,60'
                ]
            )

            context = browser.new_context(
                user_agent='Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36',
                viewport={'width': 1280, 'height': 800}
            )

            page = context.new_page()

            log(f"🌐 Navigating to UNGM Procurement Notices: {NOTICES_URL}...")
            page.goto(NOTICES_URL, timeout=35000)
            page.wait_for_timeout(1500)

            # Apply Search Query if specified
            if query and query.strip():
                log(f"🔍 Applying search filter in live browser: '{query.strip()}'...")
                title_input = page.query_selector('#Title, input[name="Title"]')
                if title_input:
                    title_input.fill(query.strip())
                    page.wait_for_timeout(400)
                    # Trigger search
                    search_btn = page.query_selector('#btnSearch, input[value="Search"], button:has-text("Search")')
                    if search_btn:
                        search_btn.click()
                    else:
                        title_input.press('Enter')
                    page.wait_for_timeout(2000)

            log("Waiting for procurement notices table to populate...")
            page.wait_for_selector('.tableRow[data-noticeid]', timeout=18000)

            # Collect rows
            rows = page.query_selector_all('.tableRow[data-noticeid]')
            log(f"Found {len(rows)} active procurement notice rows on UNGM page.")

            for idx, row in enumerate(rows):
                if len(all_tenders) >= limit:
                    log(f"Reached requested limit of {limit} notices.")
                    break

                nid = row.get_attribute('data-noticeid')
                if not nid or nid in seen_ids:
                    continue
                seen_ids.add(nid)

                # Scroll notice into view on the live screen
                row.scroll_into_view_if_needed()

                # Highlight the current notice with a visible outline on screen
                row.evaluate("el => { el.style.outline = '3px solid #2563eb'; el.style.backgroundColor = '#eff6ff'; }")
                time.sleep(0.3)

                # Extract summary columns
                title_el = row.query_selector('.resultTitle')
                title = clean_text(title_el.inner_text()) if title_el else "UN Procurement Notice"
                title = re.sub(r"\s*Open in a new window\s*$", "", title, flags=re.IGNORECASE).strip()

                agency_el = row.query_selector('.resultAgency')
                agency = clean_text(agency_el.inner_text()) if agency_el else "UN Agency"

                # Filter by agency if requested
                if agency_name and agency_name != "All Agencies" and agency_name.lower() not in agency.lower():
                    row.evaluate("el => { el.style.outline = 'none'; el.style.backgroundColor = ''; }")
                    continue

                deadline_el = row.query_selector('.deadline')
                deadline = ""
                if deadline_el:
                    raw_dl = deadline_el.inner_text()
                    deadline = re.sub(r"\s+\d+\.\d+.*$", "", raw_dl).strip()

                # General cells for published date, reference, type, country
                cells = row.query_selector_all('.tableCell')
                published_date = ""
                notice_type = ""
                reference = ""
                country = ""

                if len(cells) >= 8:
                    published_date = clean_text(cells[3].inner_text())
                    notice_type = clean_text(cells[5].inner_text())
                    reference = clean_text(cells[6].inner_text())
                    country = clean_text(cells[7].inner_text())

                tender = {
                    "Notice ID": str(nid),
                    "Title": title,
                    "Agency": agency,
                    "Reference": reference,
                    "Notice Type": notice_type,
                    "Published Date": published_date,
                    "Deadline Date": deadline,
                    "Beneficiary Country": country,
                    "Link": f"{BASE_URL}/Public/Notice/{nid}",
                    "registration_level": "Basic",
                    "description": "",
                    "documents": [],
                    "contacts": [],
                    "unspsc_codes": []
                }

                log(f"[{len(all_tenders) + 1}/{limit}] 🕷️ Spider Inspecting #{nid}: [{agency}] {title[:45]}...")

                # Deep specifications extraction by clicking modal on the live screen
                if extract_deep:
                    try:
                        title_click = row.query_selector('.resultTitle a, .resultTitle')
                        if title_click:
                            title_click.click()
                            page.wait_for_timeout(1200)

                            # Wait for modal dialog
                            modal = page.query_selector('#divNoticeDetail, .modal, .ui-dialog')
                            if modal:
                                modal_html = page.inner_html('body')
                                deep_data = parse_tender_detail_page(modal_html, notice_id=nid)

                                tender.update({
                                    "registration_level": deep_data.get("registration_level") or tender.get("registration_level", "Basic"),
                                    "description": deep_data.get("description", ""),
                                    "beneficiary_countries": deep_data.get("beneficiary_countries", []),
                                    "contacts": deep_data.get("contacts", []),
                                    "documents": deep_data.get("documents", []),
                                    "links": deep_data.get("links", []),
                                    "unspsc_codes": deep_data.get("unspsc_codes", []),
                                    "sustainability": deep_data.get("sustainability", "")
                                })
                                if deep_data.get("beneficiary_countries"):
                                    tender["Beneficiary Country"] = ", ".join(deep_data["beneficiary_countries"])

                            # Dismiss modal smoothly on the live screen
                            page.keyboard.press("Escape")
                            page.wait_for_timeout(400)
                    except Exception as e:
                        log(f"Notice #{nid} popup read: {e}")
                        page.keyboard.press("Escape")

                # Document downloading
                if download_docs and tender.get("documents"):
                    log(f"📥 Downloading {len(tender['documents'])} attachments for Notice #{nid}...")
                    try:
                        d_dir = download_dir or DEFAULT_DOWNLOAD_DIR
                        downloaded = download_tender_documents(tender, download_dir=d_dir, log_callback=log)
                        tender["downloaded_files"] = downloaded
                    except Exception as e:
                        log(f"Document download error: {e}")

                # Remove highlight from row
                row.evaluate("el => { el.style.outline = 'none'; el.style.backgroundColor = ''; }")

                all_tenders.append(tender)

                if progress_callback:
                    progress_callback(len(all_tenders), limit, tender)

                time.sleep(0.4)

            log(f"✅ Extraction completed! Total notices extracted: {len(all_tenders)}")
            browser.close()

    except Exception as e:
        log(f"Live browser crawler encountered error: {e}. Falling back to background session API...")
        fallback_results = scrape_ungm_procurements(
            limit=limit,
            query=query,
            extract_deep=extract_deep,
            download_docs=download_docs,
            log_callback=log_callback
        )
        if fallback_results:
            all_tenders = fallback_results

    if all_tenders:
        save_outputs(all_tenders)

    return all_tenders
