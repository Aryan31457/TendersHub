import json
import urllib.parse
import webbrowser
import requests
from bs4 import BeautifulSoup
from config import BASE_URL, NOTICES_URL, POPUP_URL
from detail_parser import flatten_tender_dict, parse_tender_detail_page, parse_unspsc_html
from doc_downloader import download_tender_documents


def search_tender_by_id(notice_id, download_docs=False, launch_browser=False, log_callback=None):
    """
    Searches and extracts complete details for a single UNGM procurement notice by its Notice ID.

    Args:
        notice_id (str or int): The UNGM Notice ID (e.g. '236081', '323060').
        download_docs (bool): Whether to download attached bidding documents.
        launch_browser (bool): Whether to open the live UNGM notice in default web browser.
        log_callback (callable, optional): Logging callback.

    Returns:
        dict: Complete tender data dictionary.
    """
    def log(msg):
        if log_callback:
            log_callback(msg)
        print(f"[SEARCH_BY_ID] {msg}")

    notice_id = str(notice_id).strip()
    direct_url = f"{BASE_URL}/Public/Notice/{notice_id}"
    popup_url = f"{POPUP_URL}/{notice_id}"

    log(f"Looking up UNGM Procurement Notice #{notice_id}...")

    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
        "X-Requested-With": "XMLHttpRequest",
        "Referer": NOTICES_URL
    }

    session = requests.Session()
    try:
        resp = session.get(popup_url, headers=headers, timeout=20)
        if resp.status_code != 200:
            log(f"Failed to fetch popup details for #{notice_id}. HTTP Status: {resp.status_code}")
            return None

        deep_data = parse_tender_detail_page(resp.text, notice_id=notice_id)
        if not deep_data.get("title") and not deep_data.get("agency"):
            log(f"Notice #{notice_id} does not appear to contain valid procurement data.")
            return None

        # Fetch lazy-loaded UNSPSC tree
        unspsc_url = deep_data.get("unspsc_data_url") or f"/Public/Notice/Unspscs/{notice_id}"
        try:
            u_full = f"{BASE_URL}{unspsc_url}" if unspsc_url.startswith("/") else unspsc_url
            u_resp = session.get(u_full, headers=headers, timeout=15)
            if u_resp.status_code == 200:
                codes = parse_unspsc_html(u_resp.text)
                if codes:
                    deep_data["unspsc_codes"] = codes
        except Exception:
            pass

        tender = {
            "Notice ID": notice_id,
            "Title": deep_data.get("title", ""),
            "Agency": deep_data.get("agency", ""),
            "Reference": deep_data.get("reference", ""),
            "Notice Type": deep_data.get("notice_type", ""),
            "Published Date": deep_data.get("published_on", ""),
            "Deadline Date": deep_data.get("deadline_on", ""),
            "Beneficiary Country": ", ".join(deep_data.get("beneficiary_countries", [])),
            "Link": direct_url,
            "registration_level": deep_data.get("registration_level", ""),
            "description": deep_data.get("description", ""),
            "beneficiary_countries": deep_data.get("beneficiary_countries", []),
            "contacts": deep_data.get("contacts", []),
            "documents": deep_data.get("documents", []),
            "links": deep_data.get("links", []),
            "unspsc_codes": deep_data.get("unspsc_codes", []),
            "sustainability": deep_data.get("sustainability", "")
        }

        log(f"Successfully retrieved Notice #{notice_id}: [{tender['Agency']}] {tender['Title']}")
        log(f"Deadline: {tender['Deadline Date']} | Reference: {tender['Reference']}")
        log(f"Contacts: {len(tender['contacts'])} | Documents: {len(tender['documents'])} | UNSPSC Codes: {len(tender['unspsc_codes'])}")

        if download_docs and tender["documents"]:
            log(f"Initiating download of {len(tender['documents'])} documents...")
            downloaded = download_tender_documents(tender, session=session, log_callback=log)
            tender["downloaded_files"] = downloaded

        if launch_browser:
            log(f"Opening live notice page in browser: {direct_url}")
            webbrowser.open(direct_url)

        return tender

    except Exception as e:
        log(f"Error during Notice lookup for #{notice_id}: {e}")
        return None
