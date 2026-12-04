import csv
import json
import os
from bs4 import BeautifulSoup
from detail_parser import clean_text, flatten_tender_dict, parse_tender_detail_page
from scraper import parse_summary_rows_from_html, scrape_ungm_procurements
from tender_search import search_tender_by_id


def parse_procurements_from_html_file(html_file="search_response.html", output_csv="extracted_procurements.csv"):
    """Reads saved UNGM HTML file, parses procurement notices, and outputs to CSV."""
    if not os.path.exists(html_file):
        print(f"File '{html_file}' not found. Running live scraper to fetch UNGM procurements...")
        from notifier import save_outputs
        tenders = scrape_ungm_procurements(limit=15)
        if tenders:
            save_outputs(tenders)
        return tenders

    with open(html_file, "r", encoding="utf-8") as file:
        html_content = file.read()

    tenders_data = parse_summary_rows_from_html(html_content)

    if tenders_data:
        flattened = [flatten_tender_dict(t) for t in tenders_data]
        keys = flattened[0].keys()
        with open(output_csv, "w", newline="", encoding="utf-8") as output_file:
            dict_writer = csv.DictWriter(output_file, fieldnames=keys)
            dict_writer.writeheader()
            dict_writer.writerows(flattened)
        print(f"Successfully extracted {len(tenders_data)} procurement notices to '{output_csv}'.")
    else:
        print(f"No procurement rows found in '{html_file}'.")

    return tenders_data
