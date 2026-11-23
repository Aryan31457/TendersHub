import argparse
from notifier import save_outputs, send_email_alert
from scraper import scrape_tenders


def main():
    parser = argparse.ArgumentParser(
        description="Active Tenders Scraper Pipeline with AI CAPTCHA solving, deep nested details, and document downloader."
    )
    parser.add_argument(
        "--limit",
        "-l",
        type=int,
        default=None,
        help="Maximum number of tenders to extract (e.g. --limit 10). Extracts all if omitted.",
    )
    parser.add_argument(
        "--max-pages",
        "-p",
        type=int,
        default=None,
        help="Maximum number of pages to paginate (e.g. --max-pages 2).",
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
        help="Download attached NIT documents and Work Item zip packets into ./downloads/<tender_id>/.",
    )

    args = parser.parse_args()

    limit_msg = f" (Limit: {args.limit} tenders)" if args.limit else " (All records)"
    mode_msg = " [Brief Only]" if args.no_deep else " [Deep Nested Specifications]"
    docs_msg = " [Document Downloading: Enabled]" if args.download_docs else ""
    print(f"Starting Active Tenders Scraper Pipeline{limit_msg}{mode_msg}{docs_msg}...")

    # 1. Scrape the active tenders portal
    tenders = scrape_tenders(
        limit=args.limit,
        max_pages=args.max_pages,
        extract_deep=not args.no_deep,
        download_docs=args.download_docs
    )

    if tenders:
        # 2. Save data to Excel, CSV & JSON files
        excel_file = save_outputs(tenders)

        # 3. Email the results with attachment
        send_email_alert(tenders, excel_file)
    else:
        print(
            "No active tenders were collected. Please verify that the results table loaded correctly."
        )


if __name__ == "__main__":
    main()
