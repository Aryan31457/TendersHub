from datetime import datetime
from email import encoders
from email.mime.base import MIMEBase
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
import json
import os
import smtplib
import pandas as pd
from config import RECEIVER_EMAIL, SENDER_EMAIL, SENDER_PASSWORD
from detail_parser import flatten_tender_dict


def save_outputs(tenders):
    """
    Saves scraped data into timestamped Excel, CSV, and full nested JSON files.
    Also updates 'extracted_tenders.csv' and 'extracted_tenders.json' for the offline database.
    """
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    excel_filename = f"active_tenders_{timestamp}.xlsx"
    json_filename = f"active_tenders_{timestamp}.json"
    csv_filename = f"active_tenders_{timestamp}.csv"

    # 1. Save full hierarchical data to JSON
    with open(json_filename, "w", encoding="utf-8") as f:
        json.dump(tenders, f, indent=4, ensure_ascii=False)

    with open("extracted_tenders.json", "w", encoding="utf-8") as f:
        json.dump(tenders, f, indent=4, ensure_ascii=False)

    # 2. Flatten for Excel & CSV spreadsheets
    flattened_rows = [flatten_tender_dict(t) for t in tenders]
    df = pd.DataFrame(flattened_rows)

    df.to_excel(excel_filename, index=False, engine="openpyxl")
    df.to_csv(csv_filename, index=False, encoding="utf-8")
    df.to_csv("extracted_tenders.csv", index=False, encoding="utf-8")

    print(
        f"[NOTIFIER] Successfully saved {len(tenders)} active tenders to '{excel_filename}', "
        f"'{csv_filename}', and '{json_filename}'."
    )
    return excel_filename


def send_email_alert(tenders, attachment_path):
    """Sends an email alert with the Excel report attached and highlighted summary."""
    if not tenders or not SENDER_EMAIL or not RECEIVER_EMAIL:
        print("[NOTIFIER] Skipping email delivery: Missing email config or empty list.")
        return

    subject = f"📋 Active Tenders Report ({len(tenders)} Listings) - {datetime.now().strftime('%d %b %Y')}"
    body = (
        f"Attached is the latest export containing {len(tenders)} active tenders "
        "extracted with deep nested specifications and document metadata from etenders.gov.in.\n\n"
        "Key Highlights:\n"
    )

    for idx, t in enumerate(tenders[:8], 1):
        title = t.get("Title") or t.get("work_item_details", {}).get("Title") or "Tender"
        tender_id = t.get("Tender ID", "N/A")
        val = t.get("Tender Value (INR)") or t.get("work_item_details", {}).get("Tender Value in ₹", "N/A")
        closing = t.get("Closing Date") or t.get("critical_dates", {}).get("Bid Submission End Date", "N/A")
        org = t.get("Organisation Chain", "N/A")
        body += f"{idx}. [{tender_id}] {title}\n   • Org: {org}\n   • Value: ₹{val} | Closing: {closing}\n\n"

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

        with smtplib.SMTP("smtp.gmail.com", 587) as server:
            server.starttls()
            server.login(SENDER_EMAIL, SENDER_PASSWORD)
            server.sendmail(SENDER_EMAIL, RECEIVER_EMAIL, msg.as_string())
        print("[NOTIFIER] Email alert with Excel attachment sent successfully!")
    except Exception as e:
        print(f"[NOTIFIER] Failed to send email: {e}")
