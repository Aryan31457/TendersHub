import json
import os
import smtplib
from datetime import datetime
from email import encoders
from email.mime.base import MIMEBase
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
import pandas as pd
from config import RECEIVER_EMAIL, SENDER_EMAIL, SENDER_PASSWORD, SMTP_PORT, SMTP_SERVER
from detail_parser import flatten_tender_dict


def save_outputs(tenders, output_dir=None):
    """
    Saves scraped procurement data into timestamped Excel, CSV, and full nested JSON files.
    Also updates 'extracted_procurements.csv' and 'extracted_procurements.json' for the offline database.

    Args:
        tenders (list of dict): List of tender dictionaries.
        output_dir (str, optional): Target folder path. Defaults to current directory.

    Returns:
        str: Path to the generated Excel file.
    """
    if not tenders:
        print("[NOTIFIER] Warning: Empty list of tenders, nothing to save.")
        return None

    base_dir = output_dir or os.getcwd()
    os.makedirs(base_dir, exist_ok=True)

    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    excel_filename = os.path.join(base_dir, f"active_procurements_{timestamp}.xlsx")
    json_filename = os.path.join(base_dir, f"active_procurements_{timestamp}.json")
    csv_filename = os.path.join(base_dir, f"active_procurements_{timestamp}.csv")

    # 1. Save full hierarchical data to JSON
    with open(json_filename, "w", encoding="utf-8") as f:
        json.dump(tenders, f, indent=4, ensure_ascii=False)

    with open(os.path.join(base_dir, "extracted_procurements.json"), "w", encoding="utf-8") as f:
        json.dump(tenders, f, indent=4, ensure_ascii=False)

    # 2. Flatten for Excel & CSV spreadsheets
    flattened_rows = [flatten_tender_dict(t) for t in tenders]
    df = pd.DataFrame(flattened_rows)

    df.to_excel(excel_filename, index=False, engine="openpyxl")
    df.to_csv(csv_filename, index=False, encoding="utf-8")
    df.to_csv(os.path.join(base_dir, "extracted_procurements.csv"), index=False, encoding="utf-8")

    print(
        f"[NOTIFIER] Successfully saved {len(tenders)} UN procurement tenders to '{os.path.basename(excel_filename)}', "
        f"'{os.path.basename(csv_filename)}', and '{os.path.basename(json_filename)}'."
    )
    return excel_filename


def send_email_alert(tenders, attachment_path):
    """
    Sends an email alert with the Excel report attached and highlighted summary of UN procurement opportunities.

    Args:
        tenders (list of dict): List of tender dictionaries.
        attachment_path (str): File path to attach.
    """
    if not tenders or not SENDER_EMAIL or not RECEIVER_EMAIL:
        print("[NOTIFIER] Skipping email delivery: Missing email credentials or empty list.")
        return

    subject = f"🌐 UNGM UN Procurement Opportunities ({len(tenders)} Listings) - {datetime.now().strftime('%d %b %Y')}"
    body = (
        f"Attached is the latest export containing {len(tenders)} active UN procurement notices "
        "extracted from the United Nations Global Marketplace (UNGM.org) with specifications, "
        "contacts, UNSPSC codes, and document attachments.\n\n"
        "Key Procurement Highlights:\n"
    )

    for idx, t in enumerate(tenders[:10], 1):
        title = t.get("Title") or "Procurement Notice"
        nid = t.get("Notice ID", "N/A")
        agency = t.get("Agency", "UN")
        deadline = t.get("Deadline Date", "N/A")
        country = t.get("Beneficiary Country", "Global")
        ntype = t.get("Notice Type", "Notice")
        ref = t.get("Reference", "N/A")
        link = t.get("Link", f"https://www.ungm.org/Public/Notice/{nid}")

        body += (
            f"{idx}. [{agency}] {title}\n"
            f"   • Ref: {ref} | Type: {ntype}\n"
            f"   • Destination: {country} | Deadline: {deadline}\n"
            f"   • Link: {link}\n\n"
        )

    msg = MIMEMultipart()
    msg["From"] = SENDER_EMAIL
    msg["To"] = RECEIVER_EMAIL
    msg["Subject"] = subject
    msg.attach(MIMEText(body, "plain"))

    try:
        with open(attachment_path, "rb") as attachment:
            part = MIMEBase("application", "octet-stream")
            part.set_payload(attachment.read())

        encoders.encode_base64(part)
        part.add_header(
            "Content-Disposition",
            f"attachment; filename={os.path.basename(attachment_path)}",
        )
        msg.attach(part)

        with smtplib.SMTP(SMTP_SERVER, SMTP_PORT) as server:
            server.starttls()
            server.login(SENDER_EMAIL, SENDER_PASSWORD)
            server.sendmail(SENDER_EMAIL, RECEIVER_EMAIL, msg.as_string())
        print("[NOTIFIER] Email alert with Excel report sent successfully!")
    except Exception as e:
        print(f"[NOTIFIER] Failed to send email alert: {e}")
