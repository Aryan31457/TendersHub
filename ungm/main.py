import argparse
import sys
from config import COMMON_AGENCIES
from notifier import save_outputs, send_email_alert
from scraper import scrape_ungm_procurements
from tender_search import search_tender_by_id


def main():
    parser = argparse.ArgumentParser(
        description="UNGM (United Nations Global Marketplace) Procurement Opportunities Scraper Pipeline."
    )
    parser.add_argument(
        "--limit",
        "-l",
        type=int,
        default=None,
        help="Maximum number of procurement notices to extract (e.g. --limit 15). Extracts all if omitted.",
    )
    parser.add_argument(
        "--max-pages",
        "-p",
        type=int,
        default=None,
        help="Maximum number of pages to paginate (e.g. --max-pages 2). 15 records per page.",
    )
    parser.add_argument(
        "--query",
        "-q",
        type=str,
        default="",
        help="Search query or procurement title keywords.",
    )
    parser.add_argument(
        "--agency",
        "-a",
        type=str,
        default=None,
        help="Filter by UN agency name (e.g. UNDP, UNICEF, WHO, FAO, IAEA, UNOPS) or Agency ID.",
    )
    parser.add_argument(
        "--no-deep",
        action="store_true",
        default=False,
        help="Skip deep nested details extraction (brief listings only).",
    )
    parser.add_argument(
        "--download-docs",
        "-d",
        action="store_true",
        default=False,
        help="Download attached NIT and bidding documents into ./downloads/<notice_id>/.",
    )
    parser.add_argument(
        "--search-id",
        type=str,
        default=None,
        help="Directly fetch complete details for a single UNGM Notice ID (e.g. --search-id 236081).",
    )
    parser.add_argument(
        "--browser",
        action="store_true",
        default=False,
        help="Open notice page in browser (used with --search-id).",
    )
    parser.add_argument(
        "--email",
        "-e",
        action="store_true",
        default=False,
        help="Send email alert with Excel attachment upon completion.",
    )

    args = parser.parse_args()

    # Direct search by ID mode
    if args.search_id:
        print(f"Executing direct lookup for UNGM Notice ID: {args.search_id}...")
        tender = search_tender_by_id(
            notice_id=args.search_id,
            download_docs=args.download_docs,
            launch_browser=args.browser
        )
        if tender:
            excel_file = save_outputs([tender])
            if args.email:
                send_email_alert([tender], excel_file)
        else:
            print(f"Could not retrieve Notice #{args.search_id}.")
        return

    # Agency lookup
    agency_id = None
    if args.agency:
        agency_clean = args.agency.strip()
        agency_id = COMMON_AGENCIES.get(agency_clean, agency_clean if agency_clean.isdigit() else None)
        if not agency_id:
            # Case-insensitive match
            for k, v in COMMON_AGENCIES.items():
                if k.lower() == agency_clean.lower():
                    agency_id = v
                    break

    limit_msg = f" (Limit: {args.limit} notices)" if args.limit else " (All records)"
    mode_msg = " [Brief Only]" if args.no_deep else " [Deep Nested Specifications]"
    docs_msg = " [Document Downloading: Enabled]" if args.download_docs else ""
    query_msg = f" [Query: '{args.query}']" if args.query else ""
    agency_msg = f" [Agency: {args.agency} (ID: {agency_id})]" if args.agency else ""

    print(f"Starting UNGM Procurement Scraper Pipeline{limit_msg}{query_msg}{agency_msg}{mode_msg}{docs_msg}...")

    # 1. Scrape the UNGM portal
    tenders = scrape_ungm_procurements(
        limit=args.limit,
        max_pages=args.max_pages,
        query=args.query,
        agency_id=agency_id,
        extract_deep=not args.no_deep,
        download_docs=args.download_docs
    )

    if tenders:
        # 2. Save data to Excel, CSV & JSON files
        excel_file = save_outputs(tenders)

        # 3. Email the results with attachment if requested
        if args.email:
            send_email_alert(tenders, excel_file)
    else:
        print("No procurement opportunities were collected. Please check query filters and connection.")


if __name__ == "__main__":
    main()
