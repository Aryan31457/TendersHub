import re
import urllib.parse
from bs4 import BeautifulSoup


def clean_text(text):
    """Cleans excess whitespace, newlines, and non-breaking spaces."""
    if not text:
        return ""
    return re.sub(r"\s+", " ", text).replace("\xa0", " ").strip()


def parse_tender_detail_page(html_content, base_url="https://etenders.gov.in/eprocure/app"):
    """
    Comprehensive parser for official eProcurement tender detail HTML.
    Extracts each possible nested information block:
      - Basic Details
      - Payment Instruments
      - Covers Information (nested list)
      - Tender Fee Details
      - EMD Fee Details
      - Work Item Details
      - Critical Dates
      - NIT Documents (nested list with names, sizes, descriptions, links)
      - Work Item Documents (nested list with types, names, sizes, descriptions)
      - Zip Packet Download Link
      - Tender Inviting Authority
      - Corrigenda / Amendments
    """
    soup = BeautifulSoup(html_content, "html.parser")

    data = {
        "basic_details": {},
        "payment_instruments": [],
        "covers": [],
        "tender_fee_details": {},
        "emd_fee_details": {},
        "work_item_details": {},
        "critical_dates": {},
        "nit_documents": [],
        "work_item_documents": [],
        "zip_download_url": None,
        "tender_inviting_authority": {},
        "corrigenda": []
    }

    def extract_key_values(table):
        kv = {}
        for row in table.find_all("tr", recursive=False) or table.find_all("tr"):
            cols = row.find_all(["td", "th"], recursive=False)
            i = 0
            while i < len(cols) - 1:
                k = clean_text(cols[i].get_text())
                v = clean_text(cols[i + 1].get_text())
                # Ignore table headers or blank cells
                if k and v and k != v and not k.startswith("---") and len(k) < 80:
                    kv[k] = v
                    i += 2
                else:
                    i += 1
        return kv

    # Inspect each tablebg element
    for tbl in soup.find_all("table", class_="tablebg"):
        tbl_text = clean_text(tbl.get_text())
        if not tbl_text:
            continue

        # 1. Basic Details
        if "Tender Reference Number" in tbl_text and "Tender Type" in tbl_text:
            data["basic_details"] = extract_key_values(tbl)
            continue

        # 2. Covers Information
        if "Cover No" in tbl_text and "Document Type" in tbl_text:
            cover_tbl = (
                tbl.find("table", id="packetTableView")
                or tbl.find("table", class_="list_table")
                or tbl
            )
            cur_cover_no = ""
            cur_cover_type = ""
            for r in cover_tbl.find_all("tr"):
                cells = [clean_text(td.get_text()) for td in r.find_all(["td", "th"])]
                if not cells or "Cover No" in cells[0]:
                    continue
                if len(cells) == 4:
                    c_no, c_type, c_desc, c_doc = cells
                    if c_no:
                        cur_cover_no = c_no
                    if c_type:
                        cur_cover_type = c_type
                    data["covers"].append({
                        "Cover No": cur_cover_no,
                        "Cover Type": cur_cover_type,
                        "Description": c_desc,
                        "Document Type": c_doc
                    })
            continue

        # 3. Tender Fee Details
        if "Tender Fee in" in tbl_text and "Fee Payable To" in tbl_text:
            data["tender_fee_details"] = extract_key_values(tbl)
            continue

        # 4. EMD Fee Details
        if "EMD Amount in" in tbl_text or ("EMD Fee Type" in tbl_text and "EMD Payable" in tbl_text):
            data["emd_fee_details"] = extract_key_values(tbl)
            continue

        # 5. Work Item Details
        if "Work Description" in tbl_text and ("Product Category" in tbl_text or "Contract Type" in tbl_text or "Bid Validity" in tbl_text):
            data["work_item_details"] = extract_key_values(tbl)
            continue

        # 6. Critical Dates
        if "Bid Opening Date" in tbl_text and ("Bid Submission Start Date" in tbl_text or "Document Download" in tbl_text):
            data["critical_dates"] = extract_key_values(tbl)
            continue

        # 7. Tender Inviting Authority
        if any(term in tbl_text for term in ["Regional Director", "Officer Inviting Tender"]) or (
            "Name" in tbl_text and "Address" in tbl_text and len(tbl.find_all("tr")) <= 5
        ):
            auth = extract_key_values(tbl)
            if any(k in auth for k in ["Name", "Address", "Officer Inviting Tender"]):
                data["tender_inviting_authority"] = auth
                continue

    # 8. Payment Instruments (if offline payment)
    for tbl in soup.find_all("table"):
        t_text = clean_text(tbl.get_text())
        if "Payment Instruments" in t_text and "Instrument Type" in t_text:
            for r in tbl.find_all("tr"):
                cols = [clean_text(td.get_text()) for td in r.find_all(["td", "th"])]
                if len(cols) >= 2 and re.match(r"^\d+$", cols[0]):
                    data["payment_instruments"].append({
                        "S.No": cols[0],
                        "Instrument Type": cols[1]
                    })

    # 9. NIT Documents
    nit_tbl = soup.find("table", id="table")
    if nit_tbl:
        for r in nit_tbl.find_all("tr"):
            cols = r.find_all("td")
            if len(cols) >= 4 and re.match(r"^\d+$", clean_text(cols[0].get_text())):
                s_no = clean_text(cols[0].get_text())
                name_col = cols[1]
                name_link = name_col.find("a", id=re.compile(r"docDownoad", re.I)) or name_col.find("a")
                doc_name = clean_text(name_link.get_text() if name_link else name_col.get_text())
                href = name_link.get("href") if name_link and name_link.has_attr("href") else ""
                if href and not href.startswith("http"):
                    href = urllib.parse.urljoin(base_url, href)
                desc = clean_text(cols[2].get_text())
                size = clean_text(cols[3].get_text())
                data["nit_documents"].append({
                    "S.No": s_no,
                    "Document Name": doc_name,
                    "Description": desc,
                    "Size (KB)": size,
                    "URL": href
                })

    # 10. Work Item Documents
    work_tbl = soup.find("table", id="workItemDocumenttable")
    if work_tbl:
        for r in work_tbl.find_all("tr"):
            cols = r.find_all("td")
            if len(cols) >= 5 and re.match(r"^\d+$", clean_text(cols[0].get_text())):
                s_no = clean_text(cols[0].get_text())
                doc_type = clean_text(cols[1].get_text())
                name_col = cols[2]
                doc_name = clean_text(name_col.get_text())
                doc_name = re.sub(r"Digital Signature.*", "", doc_name).strip()
                desc = clean_text(cols[3].get_text())
                size = clean_text(cols[4].get_text())
                data["work_item_documents"].append({
                    "S.No": s_no,
                    "Document Type": doc_type,
                    "Document Name": doc_name,
                    "Description": desc,
                    "Size (KB)": size
                })

    # 11. Zip packet URL
    zip_a = soup.find("a", id="DirectLink_8") or soup.find("a", string=re.compile("Download as zip", re.I))
    if not zip_a:
        for a in soup.find_all("a"):
            if "download as zip" in a.get_text().lower():
                zip_a = a
                break
    if zip_a and zip_a.has_attr("href"):
        zhref = zip_a["href"]
        if not zhref.startswith("http"):
            zhref = urllib.parse.urljoin(base_url, zhref)
        data["zip_download_url"] = zhref

    # 12. Corrigenda
    for c_id in ["Corrigendum", "corrigendumTable"]:
        c_tbl = soup.find("table", id=c_id)
        if c_tbl:
            for r in c_tbl.find_all("tr"):
                cols = [clean_text(td.get_text()) for td in r.find_all(["td", "th"])]
                if len(cols) >= 3 and "Corrigendum" not in cols[0]:
                    data["corrigenda"].append(cols)

    return data


def flatten_tender_dict(tender):
    """
    Flattens a deeply nested tender dictionary into a single-level dictionary
    suitable for export to Excel and CSV spreadsheets.
    """
    flat = {
        "S.No": tender.get("S.No", ""),
        "Tender ID": tender.get("Tender ID", ""),
        "Title": tender.get("Title", ""),
        "Ref No": tender.get("Ref No", ""),
        "Organisation Chain": tender.get("Organisation Chain", ""),
        "Tender Value (INR)": tender.get("Tender Value (INR)", ""),
        "Published Date": tender.get("Published Date", ""),
        "Closing Date": tender.get("Closing Date", ""),
        "Opening Date": tender.get("Opening Date", ""),
        "Link": tender.get("Link", ""),
    }

    # Basic Details
    basic = tender.get("basic_details", {})
    for k, v in basic.items():
        flat[f"Basic: {k}"] = v

    # Work Item Details
    work = tender.get("work_item_details", {})
    for k, v in work.items():
        flat[f"Work: {k}"] = v

    # Tender Fee Details
    fee = tender.get("tender_fee_details", {})
    for k, v in fee.items():
        flat[f"Fee: {k}"] = v

    # EMD Fee Details
    emd = tender.get("emd_fee_details", {})
    for k, v in emd.items():
        flat[f"EMD: {k}"] = v

    # Critical Dates
    dates = tender.get("critical_dates", {})
    for k, v in dates.items():
        flat[f"Dates: {k}"] = v

    # Inviting Authority
    auth = tender.get("tender_inviting_authority", {})
    for k, v in auth.items():
        flat[f"Authority: {k}"] = v

    # Documents summary
    nit_docs = tender.get("nit_documents", [])
    flat["NIT Documents Count"] = len(nit_docs)
    flat["NIT Document Names"] = "; ".join([d.get("Document Name", "") for d in nit_docs if d.get("Document Name")])

    work_docs = tender.get("work_item_documents", [])
    flat["Work Item Documents Count"] = len(work_docs)
    flat["Work Item Document Names"] = "; ".join([d.get("Document Name", "") for d in work_docs if d.get("Document Name")])

    covers = tender.get("covers", [])
    flat["Covers Count"] = len(covers)
    flat["Cover Types"] = "; ".join(list(dict.fromkeys([c.get("Cover Type", "") for c in covers if c.get("Cover Type")])))

    flat["Documents Downloaded Path"] = tender.get("download_directory", "")
    return flat
