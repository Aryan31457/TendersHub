import re
import time
import requests
from bs4 import BeautifulSoup
from config import BASE_URL, NOTICES_URL, PAGE_SIZE, POPUP_URL, SEARCH_URL
from detail_parser import clean_text, parse_tender_detail_page, parse_unspsc_html
from doc_downloader import download_tender_documents


def safe_get_with_retry(session, url, headers=None, max_retries=2, base_delay=1.0, timeout=15):
    """Executes a GET request with bounded retry on transient network glitches and fast exit on 429."""
    for attempt in range(max_retries):
        try:
            resp = session.get(url, headers=headers, timeout=timeout)
            if resp.status_code == 429:
                if attempt == max_retries - 1:
                    return resp
                time.sleep(base_delay)
                continue
            return resp
        except Exception as e:
            if attempt == max_retries - 1:
                raise e
            time.sleep(base_delay)
    return None


def parse_summary_rows_from_html(html_content):
    """
    Parses the summary rows returned by the UNGM /Public/Notice/Search endpoint.

    Args:
        html_content (str): HTML markup returned by the search API.

    Returns:
        list of dict: List of basic tender metadata.
    """
    soup = BeautifulSoup(html_content, "html.parser")
    rows = soup.find_all("div", class_="tableRow")
    tenders = []

    for row in rows:
        notice_id = row.get("data-noticeid")
        if not notice_id:
            continue

        cells = row.find_all("div", class_="tableCell")
        # Typically cells are:
        # [0]: Checkbox/Save button
        # [1]: Title (class resultTitle)
        # [2]: Deadline (class resultInfo1 deadline)
        # [3]: Published Date
        # [4]: UN Agency (class resultAgency)
        # [5]: Notice Type
        # [6]: Reference No (class resultInfo1)
        # [7]: Beneficiary Country / Destinations

        title_el = row.find("div", class_="resultTitle")
        title = clean_text(title_el.get_text()) if title_el else ""
        title = re.sub(r"\s*Open in a new window\s*$", "", title, flags=re.IGNORECASE).strip()

        agency_el = row.find("div", class_="resultAgency")
        agency = clean_text(agency_el.get_text()) if agency_el else ""

        deadline_el = row.find("div", class_="deadline")
        deadline = ""
        if deadline_el:
            # Deadline usually contains date, time, and remaining days
            # Clean up leftover javascript span or remaining days text
            raw_dl = deadline_el.get_text(" ", strip=True)
            # Remove trailing numbers like "9346.22634828187"
            dl_clean = re.sub(r"\s+\d+\.\d+.*$", "", raw_dl).strip()
            deadline = dl_clean

        # Extract remaining fields by positional fallback or class
        published_date = ""
        notice_type = ""
        reference = ""
        country = ""

        # Find cells without specific header classes
        data_cells = [c for c in cells if "resultOptions" not in c.get("class", [])]
        for c in data_cells:
            c_text = clean_text(c.get_text())
            classes = c.get("class", [])

            if "resultAgency" in classes:
                agency = c_text
            elif "deadline" in classes:
                pass  # Already handled
            elif "resultTitle" in classes:
                pass  # Already handled
            elif re.search(r"^\d{2}-[A-Za-z]{3}-\d{4}$", c_text):
                # Format: 29-May-2024
                published_date = c_text
            elif any(t.lower() in c_text.lower() for t in ["proposal", "bid", "eoi", "quotation", "consultant", "grant"]):
                notice_type = c_text
            elif "resultInfo1" in classes and not reference:
                reference = c_text
            elif not country and c_text and c_text != published_date and c_text != notice_type and c_text != reference:
                # The last column is typically the beneficiary country
                country = c_text

        # Fallback by exact column index if standard structure
        if len(cells) >= 8:
            if not published_date:
                published_date = clean_text(cells[3].get_text())
            if not agency:
                agency = clean_text(cells[4].get_text())
            if not notice_type:
                notice_type = clean_text(cells[5].get_text())
            if not reference:
                reference = clean_text(cells[6].get_text())
            if not country:
                country = clean_text(cells[7].get_text())

        tenders.append({
            "Notice ID": str(notice_id),
            "Title": title,
            "Agency": agency,
            "Reference": reference,
            "Notice Type": notice_type,
            "Published Date": published_date,
            "Deadline Date": deadline,
            "Beneficiary Country": country,
            "Link": f"{BASE_URL}/Public/Notice/{notice_id}"
        })

    return tenders


def scrape_ungm_procurements(
    limit=None,
    max_pages=None,
    query="",
    agency_id=None,
    country_ids=None,
    notice_types=None,
    extract_deep=True,
    download_docs=False,
    download_dir=None,
    is_active=True,
    sort_field="Deadline",
    sort_ascending=False,
    log_callback=None
):
    """
    Scrapes active United Nations procurement opportunities from UNGM.

    Args:
        limit (int, optional): Maximum total notices to extract.
        max_pages (int, optional): Maximum pages to fetch.
        query (str, optional): Search keyword or procurement title.
        agency_id (str, optional): UN Agency ID to filter by.
        country_ids (list, optional): List of country IDs.
        notice_types (list, optional): List of notice type IDs or strings.
        extract_deep (bool): Whether to fetch full popup specifications & contacts.
        download_docs (bool): Whether to download attached bidding documents.
        download_dir (str, optional): Directory to save attachments.
        is_active (bool): Whether to filter for active procurement notices.
        sort_field (str): Field to sort by ('Deadline' or 'DatePublished').
        sort_ascending (bool): Sort order.
        log_callback (callable, optional): Logging callback.

    Returns:
        list of dict: Full procurement records.
    """
    def log(msg):
        if log_callback:
            log_callback(msg)
        print(f"[UNGM_SCRAPER] {msg}")

    session = requests.Session()
    session.headers.update({
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
        "Accept-Language": "en-US,en;q=0.9"
    })

    log(f"Initializing session and visiting UNGM Notice portal: {NOTICES_URL}...")
    try:
        resp = session.get(NOTICES_URL, timeout=25)
        resp.raise_for_status()
    except Exception as e:
        log(f"Failed to access UNGM portal: {e}")
        return []

    # Extract RequestVerificationToken
    soup = BeautifulSoup(resp.text, "html.parser")
    token_input = soup.find("input", {"name": "__RequestVerificationToken"})
    if not token_input or not token_input.get("value"):
        log("Error: Could not locate __RequestVerificationToken on UNGM portal.")
        return []

    token = token_input.get("value")
    log("Successfully acquired UNGM verification session & anti-forgery token.")

    post_headers = {
        "Content-Type": "application/json; charset=UTF-8",
        "X-Requested-With": "XMLHttpRequest",
        "RequestVerificationToken": token,
        "Referer": NOTICES_URL
    }

    agencies_filter = [agency_id] if agency_id else []
    countries_filter = country_ids if isinstance(country_ids, list) else []
    notice_types_filter = notice_types if isinstance(notice_types, list) else []

    all_tenders = []
    seen_ids = set()
    page_index = 0
    max_p = max_pages if max_pages is not None else 999999

    while page_index < max_p:
        log(f"--- Fetching Results Page {page_index + 1} (Page Size: {PAGE_SIZE}) ---")

        payload = {
            "PageIndex": page_index,
            "PageSize": PAGE_SIZE,
            "Title": query or "",
            "Description": "",
            "Reference": "",
            "PublishedFrom": "",
            "PublishedTo": "",
            "DeadlineFrom": "",
            "DeadlineTo": "",
            "Countries": countries_filter,
            "Agencies": agencies_filter,
            "UNSPSCs": [],
            "NoticeTypes": notice_types_filter,
            "SortField": sort_field,
            "SortAscending": sort_ascending,
            "isPicker": False,
            "IsSustainable": False,
            "IsActive": is_active,
            "NoticeDisplayType": None,
            "NoticeSearchTotalLabelId": "lblNoticeSearchTotal",
            "TypeOfCompetitions": []
        }

        try:
            search_resp = session.post(SEARCH_URL, json=payload, headers=post_headers, timeout=25)
            if search_resp.status_code != 200:
                log(f"Search endpoint returned status {search_resp.status_code}: {search_resp.text[:200]}")
                break

            page_tenders = parse_summary_rows_from_html(search_resp.text)
            log(f"Page {page_index + 1}: Found {len(page_tenders)} procurement notices.")

            if not page_tenders:
                log("No more procurement records returned by UNGM. Reached end of catalog.")
                break

            new_on_page = 0
            for tender in page_tenders:
                nid = tender["Notice ID"]
                if nid in seen_ids:
                    continue
                seen_ids.add(nid)
                new_on_page += 1

                # Step 2: Deep nested specifications extraction
                if extract_deep:
                    log(f"Fetching deep details for Notice #{nid} [{tender['Agency']} - {tender['Title'][:40]}...]...")
                    try:
                        popup_url = f"{POPUP_URL}/{nid}"
                        p_resp = safe_get_with_retry(
                            session,
                            popup_url,
                            headers={"X-Requested-With": "XMLHttpRequest", "Referer": NOTICES_URL},
                            timeout=20
                        )
                        if p_resp and p_resp.status_code == 200:
                            deep_data = parse_tender_detail_page(p_resp.text, notice_id=nid)
                            
                            # Fetch lazy-loaded UNSPSC tree if present
                            unspsc_url = deep_data.get("unspsc_data_url") or f"/Public/Notice/Unspscs/{nid}"
                            try:
                                u_full = f"{BASE_URL}{unspsc_url}" if unspsc_url.startswith("/") else unspsc_url
                                u_resp = safe_get_with_retry(
                                    session,
                                    u_full,
                                    headers={"X-Requested-With": "XMLHttpRequest", "Referer": NOTICES_URL},
                                    timeout=15
                                )
                                if u_resp and u_resp.status_code == 200:
                                    codes = parse_unspsc_html(u_resp.text)
                                    if codes:
                                        deep_data["unspsc_codes"] = codes
                            except Exception:
                                pass

                            tender.update({
                                "registration_level": deep_data.get("registration_level", ""),
                                "description": deep_data.get("description", ""),
                                "beneficiary_countries": deep_data.get("beneficiary_countries", []),
                                "contacts": deep_data.get("contacts", []),
                                "documents": deep_data.get("documents", []),
                                "links": deep_data.get("links", []),
                                "unspsc_codes": deep_data.get("unspsc_codes", []),
                                "sustainability": deep_data.get("sustainability", "")
                            })
                            # If deep data has full country list, use it
                            if deep_data.get("beneficiary_countries"):
                                tender["Beneficiary Country"] = ", ".join(deep_data["beneficiary_countries"])
                        else:
                            st_code = p_resp.status_code if p_resp else "None"
                            log(f"Warning: Failed to fetch detail popup for #{nid} (Status: {st_code})")
                            if st_code == 429:
                                log("UNGM rate-limited detail fetches (HTTP 429); continuing with summary fields.")
                                extract_deep = False
                    except Exception as e:
                        log(f"Error extracting deep details for #{nid}: {e}")

                    # Small respectful delay between item fetches
                    time.sleep(0.3)

                # Step 3: Document Downloading
                if download_docs and tender.get("documents"):
                    log(f"Downloading {len(tender['documents'])} attached documents for Notice #{nid}...")
                    try:
                        from config import DEFAULT_DOWNLOAD_DIR
                        d_dir = download_dir or DEFAULT_DOWNLOAD_DIR
                        downloaded = download_tender_documents(tender, download_dir=d_dir, session=session, log_callback=log)
                        tender["downloaded_files"] = downloaded
                    except Exception as e:
                        log(f"Error downloading documents for #{nid}: {e}")

                all_tenders.append(tender)

                # Check limit
                if limit and len(all_tenders) >= limit:
                    log(f"Reached requested limit of {limit} procurement notices.")
                    return all_tenders

            if new_on_page == 0:
                log(f"Page {page_index + 1}: No new notices returned. Ending pagination cleanly.")
                break

            page_index += 1
            # Respectful delay between page fetches
            time.sleep(0.5)

        except Exception as e:
            log(f"Error during search pagination at page {page_index + 1}: {e}")
            break

    log(f"Scraper completed. Total active procurement notices extracted: {len(all_tenders)}")
    return all_tenders
