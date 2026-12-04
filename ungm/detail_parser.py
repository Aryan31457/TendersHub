import re
import urllib.parse
from bs4 import BeautifulSoup
from config import BASE_URL, DOWNLOAD_DOCUMENT_URL


def clean_text(text):
    """Cleans up raw text, collapses multiple whitespace, strips leading/trailing spaces."""
    if not text:
        return ""
    text = re.sub(r"[\r\n\t]+", " ", str(text))
    text = re.sub(r"\s{2,}", " ", text)
    return text.strip()


def parse_unspsc_html(unspsc_html):
    """
    Parses lazy-loaded UNSPSC tree HTML (/Public/Notice/Unspscs/<id>).

    Args:
        unspsc_html (str): Raw HTML of the UNSPSC tree.

    Returns:
        list of dict: List of UNSPSC codes and descriptions.
    """
    if not unspsc_html:
        return []
    soup = BeautifulSoup(unspsc_html, "html.parser")
    codes = []
    for node in soup.find_all(class_="unspscNode"):
        name_el = node.find(class_="nodeName")
        if name_el:
            text = clean_text(name_el.get_text(" ", strip=True))
            m = re.match(r"^(\d{8}|[A-Z])\s*[-–—]\s*(.*)$", text)
            if m:
                code_obj = {"code": m.group(1), "description": m.group(2).strip()}
                if code_obj not in codes:
                    codes.append(code_obj)
    return codes


def parse_tender_detail_page(html_content, notice_id=None):
    """
    Parses the full popup HTML dialog from UNGM (/Public/Notice/Popup/<id>).
    Extracts deep nested specifications, description, contacts, documents, links, and UNSPSC codes.

    Args:
        html_content (str): HTML content of the notice detail popup.
        notice_id (str or int, optional): Notice ID.

    Returns:
        dict: Structured tender detail information.
    """
    if not html_content:
        return {}

    soup = BeautifulSoup(html_content, "html.parser")
    detail = {
        "notice_id": str(notice_id) if notice_id else "",
        "title": "",
        "agency": "",
        "reference": "",
        "published_on": "",
        "deadline_on": "",
        "notice_type": "",
        "registration_level": "",
        "beneficiary_countries": [],
        "description": "",
        "unspsc_codes": [],
        "contacts": [],
        "links": [],
        "documents": [],
        "sustainability": ""
    }

    # 1. Title and Agency
    title_elem = soup.find("span", class_="title") or soup.find("h1") or soup.find("h2")
    if title_elem:
        detail["title"] = clean_text(title_elem.get_text())

    agency_elem = soup.find("div", class_="title")
    if agency_elem:
        detail["agency"] = clean_text(agency_elem.get_text())

    # 2. Key-Value Specifications (Reference, Registration level, Published on, Deadline on, etc.)
    # In UNGM popup, labels are often div/span with class 'header', 'field', 'label', or bold text
    for tag in soup.find_all(["div", "span", "p", "label", "td", "th"]):
        text = tag.get_text(strip=True)
        sibling = tag.find_next_sibling()
        val = sibling.get_text(strip=True) if sibling else ""

        if text.startswith("Reference:"):
            detail["reference"] = clean_text(val or text.replace("Reference:", ""))
        elif text.startswith("Registration level:"):
            detail["registration_level"] = clean_text(val or text.replace("Registration level:", ""))
        elif text.startswith("Published on:"):
            detail["published_on"] = clean_text(val or text.replace("Published on:", ""))
        elif text.startswith("Deadline on:"):
            detail["deadline_on"] = clean_text(val or text.replace("Deadline on:", ""))
        elif "Beneficiary countr" in text:
            raw_countries = val or text.split(":", 1)[-1]
            if raw_countries:
                detail["beneficiary_countries"] = [c.strip() for c in raw_countries.split(",") if c.strip()]

    # 3. Description Tab / Content
    desc_elem = soup.find("div", id="noticeDescription") or soup.find("div", class_="noticeDescription")
    if not desc_elem:
        # Look for heading 'Description' and next siblings
        for h in soup.find_all(["div", "h2", "h3", "h4", "span"], class_="title"):
            if "description" in h.get_text(strip=True).lower():
                parent = h.find_parent("div")
                if parent:
                    desc_elem = parent.find("p") or parent.find("div", class_=lambda c: c != "title")
                break

    if desc_elem:
        detail["description"] = clean_text(desc_elem.get_text(separator="\n"))
    else:
        # Fallback to search within entire text for Description block
        desc_match = re.search(r"Description\s*[\r\n]+(.*?)(?=Contacts|Links|UNSPSC|Documents|$)", soup.get_text(), re.DOTALL | re.IGNORECASE)
        if desc_match:
            detail["description"] = clean_text(desc_match.group(1))

    # 4. Contacts Tab (#contacts-tab)
    contacts_tab = soup.find(id="contacts-tab")
    if contacts_tab:
        contacts_list = []
        for cdiv in contacts_tab.find_all(class_=lambda c: c and "contact" in c.lower()):
            c_text = cdiv.get_text(" ", strip=True)
            if not c_text:
                continue

            contact_obj = {}
            email_match = re.search(r"Email(?:\s*address)?:\s*([^\s,]+@[^\s,]+)", c_text, re.IGNORECASE)
            if email_match:
                contact_obj["email"] = email_match.group(1)
            else:
                email_tag = cdiv.find("a", href=lambda h: h and h.startswith("mailto:"))
                if email_tag:
                    contact_obj["email"] = email_tag.get_text(strip=True)

            surname_match = re.search(r"Surname:\s*([^,\n]+?)(?=\s*First|\s*Email|\s*Phone|$)", c_text, re.IGNORECASE)
            if surname_match:
                contact_obj["surname"] = surname_match.group(1).strip()

            firstname_match = re.search(r"First\s*name:\s*([^,\n]+?)(?=\s*Surname|\s*Email|\s*Phone|$)", c_text, re.IGNORECASE)
            if firstname_match:
                contact_obj["first_name"] = firstname_match.group(1).strip()

            phone_match = re.search(r"Telephone(?:\s*number)?:\s*([^,\n]+?)(?=\s*Email|\s*Surname|$)", c_text, re.IGNORECASE)
            if phone_match:
                contact_obj["phone"] = phone_match.group(1).strip()

            if contact_obj and contact_obj not in contacts_list:
                contacts_list.append(contact_obj)

        if not contacts_list:
            # Fallback text parse
            email_match = re.search(r"([a-zA-Z0-9_.+-]+@[a-zA-Z0-9-]+\.[a-zA-Z0-9-.]+)", contacts_tab.get_text())
            if email_match:
                contacts_list.append({"email": email_match.group(1), "raw_text": clean_text(contacts_tab.get_text())})

        detail["contacts"] = contacts_list

    # 5. Documents Tab (#documents-tab)
    docs_tab = soup.find(id="documents-tab")
    if docs_tab:
        documents_list = []
        for a in docs_tab.find_all("a", class_=lambda c: c and ("lnkShowDocument" in c or "Document" in c)):
            doc_name = clean_text(a.get_text())
            href = a.get("href", "")
            if not href:
                continue

            full_href = urllib.parse.urljoin(BASE_URL, href)
            # Extract documentId and noticeId from href
            qs = urllib.parse.parse_qs(urllib.parse.urlparse(full_href).query)
            doc_id = qs.get("documentId", [""])[0]
            n_id = qs.get("noticeId", [str(notice_id)])[0]

            documents_list.append({
                "filename": doc_name,
                "document_id": doc_id,
                "notice_id": n_id,
                "download_url": full_href
            })
        detail["documents"] = documents_list

    # 6. Links Tab (#links-tab)
    links_tab = soup.find(id="links-tab")
    if links_tab:
        links_list = []
        for row in links_tab.find_all("tr"):
            cols = row.find_all(["td", "th"])
            if len(cols) >= 2:
                link_tag = cols[0].find("a")
                desc_tag = cols[1]
                url = link_tag.get("href", "") if link_tag else cols[0].get_text(strip=True)
                desc = clean_text(desc_tag.get_text())
                if url and url != "Link":
                    links_list.append({"url": url, "description": desc})
            elif len(cols) == 1:
                link_tag = cols[0].find("a")
                if link_tag and link_tag.get("href"):
                    links_list.append({"url": link_tag.get("href"), "description": clean_text(link_tag.get_text())})

        if not links_list:
            for a in links_tab.find_all("a"):
                href = a.get("href", "")
                if href and href.startswith("http"):
                    links_list.append({"url": href, "description": clean_text(a.get_text())})

        detail["links"] = links_list

    # 7. UNSPSC Codes Tab (#unspscs-tab)
    unspsc_tab = soup.find(id="unspscs-tab")
    if unspsc_tab:
        data_url = unspsc_tab.get("data-url", "")
        if data_url:
            detail["unspsc_data_url"] = data_url

        codes = []
        for item in unspsc_tab.find_all(["li", "tr", "div", "span"], class_=lambda c: c and any(k in str(c).lower() for k in ["code", "unspsc", "item", "filterdiv"])):
            t = clean_text(item.get_text())
            # Match patterns like "72101500 - Building maintenance service" or "72101500"
            m = re.match(r"^(\d{8})\s*[-–—]?\s*(.*)$", t)
            if m:
                code_obj = {"code": m.group(1), "description": m.group(2).strip()}
                if code_obj not in codes:
                    codes.append(code_obj)
            elif re.search(r"\b\d{8}\b", t):
                for match in re.finditer(r"\b(\d{8})\b\s*[-–—]?\s*([^\n\r,;]*)", t):
                    code_obj = {"code": match.group(1), "description": match.group(2).strip()}
                    if code_obj not in codes:
                        codes.append(code_obj)

        if not codes:
            # Fallback regex search on the entire tab text
            for match in re.finditer(r"\b(\d{8})\b\s*[-–—]?\s*([^\n\r,;]+)", unspsc_tab.get_text()):
                code_obj = {"code": match.group(1), "description": match.group(2).strip()}
                if code_obj not in codes:
                    codes.append(code_obj)

        detail["unspsc_codes"] = codes

    # 8. Sustainability Tab (#sustainability-tab)
    sust_tab = soup.find(id="sustainability-tab")
    if sust_tab:
        detail["sustainability"] = clean_text(sust_tab.get_text(separator=" "))

    return detail


def flatten_tender_dict(tender):
    """
    Flattens a tender dictionary (including nested specifications, contacts, and documents)
    into a flat 1D dictionary suitable for Excel and CSV export.

    Args:
        tender (dict): Tender record dictionary.

    Returns:
        dict: Flattened key-value record.
    """
    flat = {
        "Notice ID": tender.get("Notice ID") or tender.get("notice_id", ""),
        "Title": tender.get("Title") or tender.get("title", ""),
        "Agency": tender.get("Agency") or tender.get("agency", ""),
        "Reference No": tender.get("Reference") or tender.get("reference", ""),
        "Notice Type": tender.get("Notice Type") or tender.get("notice_type", ""),
        "Published Date": tender.get("Published Date") or tender.get("published_on", ""),
        "Deadline Date": tender.get("Deadline Date") or tender.get("deadline_on", ""),
        "Beneficiary Country": tender.get("Beneficiary Country") or ", ".join(tender.get("beneficiary_countries", [])),
        "Registration Level": tender.get("registration_level", ""),
        "UNGM Permlink": tender.get("Link") or f"https://www.ungm.org/Public/Notice/{tender.get('Notice ID') or tender.get('notice_id', '')}",
        "Description": tender.get("description", ""),
        "Sustainability Criteria": tender.get("sustainability", ""),
    }

    # Format contacts into a concise readable string
    contacts = tender.get("contacts", [])
    if contacts:
        contact_strs = []
        for c in contacts:
            parts = []
            name = f"{c.get('first_name', '')} {c.get('surname', '')}".strip()
            if name:
                parts.append(name)
            if c.get("email"):
                parts.append(c["email"])
            if c.get("phone"):
                parts.append(f"Tel: {c['phone']}")
            if parts:
                contact_strs.append(" | ".join(parts))
        flat["Contacts"] = "; ".join(contact_strs)
    else:
        flat["Contacts"] = ""

    # Format documents list
    docs = tender.get("documents", [])
    if docs:
        doc_names = [d.get("filename", "") for d in docs if d.get("filename")]
        flat["Attached Documents Count"] = len(docs)
        flat["Attached Document Names"] = "; ".join(doc_names)
    else:
        flat["Attached Documents Count"] = 0
        flat["Attached Document Names"] = ""

    # Format UNSPSC codes
    unspsc = tender.get("unspsc_codes", [])
    if unspsc:
        code_strs = [f"{u.get('code', '')}: {u.get('description', '')}".strip(": ") for u in unspsc]
        flat["UNSPSC Codes"] = "; ".join(code_strs)
    else:
        flat["UNSPSC Codes"] = ""

    # Format External Links
    links = tender.get("links", [])
    if links:
        link_strs = [f"{l.get('url', '')} ({l.get('description', '')})".strip(" ()") for l in links]
        flat["External Links"] = "; ".join(link_strs)
    else:
        flat["External Links"] = ""

    return flat
