import os
import re
import urllib.parse
import requests
from config import BASE_URL, DEFAULT_DOWNLOAD_DIR


def sanitize_filename(filename):
    """Removes invalid file system characters for Windows/Linux compatibility."""
    if not filename:
        return "document"
    # Remove characters invalid in Windows filenames: \ / : * ? " < > |
    clean = re.sub(r'[\\/*?:"<>|]', "_", filename)
    clean = clean.strip(" .")
    return clean[:200] if clean else "document"


def download_tender_documents(tender, download_dir=DEFAULT_DOWNLOAD_DIR, session=None, log_callback=None):
    """
    Downloads all attached NIT and bidding documents for a procurement notice into ./downloads/<notice_id>/.

    Args:
        tender (dict): Tender dictionary containing 'documents' or 'Notice ID'.
        download_dir (str): Base directory for saving downloads.
        session (requests.Session, optional): Existing requests session with cookies.
        log_callback (callable, optional): Logging callback function.

    Returns:
        list of str: Local file paths of downloaded documents.
    """
    def log(msg):
        if log_callback:
            log_callback(msg)
        print(f"[DOC_DOWNLOADER] {msg}")

    notice_id = tender.get("Notice ID") or tender.get("notice_id") or "unknown"
    documents = tender.get("documents", [])

    if not documents:
        log(f"Notice {notice_id} has no documents attached to download.")
        return []

    target_dir = os.path.join(download_dir, str(notice_id))
    os.makedirs(target_dir, exist_ok=True)

    http = session or requests.Session()
    downloaded_paths = []

    for doc in documents:
        raw_name = doc.get("filename") or f"doc_{doc.get('document_id', 'file')}"
        safe_name = sanitize_filename(raw_name)
        target_path = os.path.join(target_dir, safe_name)

        download_url = doc.get("download_url")
        if not download_url:
            doc_id = doc.get("document_id")
            if doc_id:
                download_url = f"{BASE_URL}/Public/Notice/DownloadDocument?noticeId={notice_id}&documentId={doc_id}"
            else:
                continue

        # Check if already downloaded
        if os.path.exists(target_path) and os.path.getsize(target_path) > 0:
            log(f"Notice {notice_id}: File '{safe_name}' already exists ({os.path.getsize(target_path):,} bytes). Skipping.")
            downloaded_paths.append(target_path)
            continue

        headers = {
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
            "Referer": f"{BASE_URL}/Public/Notice/{notice_id}"
        }

        try:
            log(f"Notice {notice_id}: Downloading '{safe_name}'...")
            resp = http.get(download_url, headers=headers, stream=True, timeout=30)

            if resp.status_code == 200:
                # Check if server suggested a filename via Content-Disposition
                cd = resp.headers.get("content-disposition", "")
                cd_match = re.search(r'filename\*?=(?:UTF-8\'\')?["\']?([^"\';]+)["\']?', cd, re.IGNORECASE)
                if cd_match:
                    server_filename = urllib.parse.unquote(cd_match.group(1))
                    target_path = os.path.join(target_dir, sanitize_filename(server_filename))

                total_bytes = 0
                with open(target_path, "wb") as f:
                    for chunk in resp.iter_content(chunk_size=32768):
                        if chunk:
                            f.write(chunk)
                            total_bytes += len(chunk)

                if total_bytes > 0:
                    log(f"Notice {notice_id}: Successfully downloaded '{os.path.basename(target_path)}' ({total_bytes:,} bytes).")
                    downloaded_paths.append(target_path)
                else:
                    log(f"Notice {notice_id}: Downloaded file '{safe_name}' was empty.")
                    if os.path.exists(target_path):
                        os.remove(target_path)
            else:
                log(f"Notice {notice_id}: HTTP {resp.status_code} error downloading '{safe_name}'.")

        except Exception as e:
            log(f"Notice {notice_id}: Error downloading '{safe_name}': {e}")

    return downloaded_paths
