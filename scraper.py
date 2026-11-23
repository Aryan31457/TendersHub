import os
import re
import time
from playwright.sync_api import sync_playwright
from captcha_solver import solve_captcha_with_ai
from config import MAX_PAGES, URL
from detail_parser import parse_tender_detail_page
from doc_downloader import download_tender_documents
from script import parse_tenders_from_html


def scrape_tenders(limit=None, max_pages=None, extract_deep=True, download_docs=False, log_callback=None):
    """
    Scrapes active tenders from the portal with AI CAPTCHA solving,
    deep nested details extraction, and optional document downloading.

    Args:
        limit (int, optional): Max number of tenders to extract.
        max_pages (int, optional): Max pages to paginate.
        extract_deep (bool): Whether to extract deep nested information from detail pages.
        download_docs (bool): Whether to download attached NIT and Work Item documents.
        log_callback (callable, optional): Callback for status updates.

    Returns:
        list of dict: Full active tenders data with nested sections.
    """
    def log(msg):
        if log_callback:
            log_callback(msg)
        print(f"[SCRAPER] {msg}")

    tenders_list = []
    target_pages = max_pages if max_pages is not None else MAX_PAGES

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=False)
        context = browser.new_context(accept_downloads=True)
        page = context.new_page()

        log(f"Navigating to Active Tenders portal: {URL}...")
        page.goto(URL, timeout=60000)
        log(f"Reached portal URL: {page.url}")

        # Optional: Select sorting by 'Published Date' if radio button exists
        try:
            page.click(
                "input#published, input[id='published'], input[value='Published Date']",
                timeout=2000,
            )
        except Exception:
            pass

        # 1. Automated AI CAPTCHA Handling with Retries
        captcha_input_selector = (
            "input#captchaText, input[name='captchaText'], input[name*='Captcha' i], input[id*='captcha' i]"
        )
        max_retries = 5
        success = False

        for attempt in range(max_retries):
            try:
                log(f"--- CAPTCHA Attempt {attempt + 1}/{max_retries} ---")
                page.wait_for_selector(
                    "img#captchaImage, img[id*='captcha' i], img[src*='captcha']",
                    timeout=10000,
                )

                solved_code = solve_captcha_with_ai(page)
                if not solved_code:
                    raise ValueError("Received empty code from CAPTCHA solver.")

                page.fill(captcha_input_selector, solved_code)
                log(f"Filled CAPTCHA: '{solved_code}' (Preserving exact case-sensitivity).")
                time.sleep(1)

                log("Submitting Search form and awaiting verification...")
                page.click("input#Submit, input[value='Search'], button:has-text('Search')")

                try:
                    page.wait_for_load_state("domcontentloaded", timeout=10000)
                except Exception:
                    pass
                page.wait_for_timeout(2000)

                html_check = page.content()
                test_tenders = parse_tenders_from_html(html_check, base_url=page.url or URL)
                if len(test_tenders) > 0 or page.locator("table#table.list_table tr, table.list_table tr").count() > 2:
                    log("CAPTCHA accepted and active tenders table loaded successfully!")
                    success = True
                    break
                else:
                    log(f"Attempt {attempt + 1}: CAPTCHA rejected or table not loaded. Reloading...")
                    page.goto(URL, timeout=60000)
                    try:
                        page.click(
                            "input#published, input[id='published'], input[value='Published Date']",
                            timeout=2000,
                        )
                    except Exception:
                        pass
                    page.wait_for_timeout(1000)
            except Exception as e:
                log(f"Error during CAPTCHA execution (Attempt {attempt + 1}): {e}")
                try:
                    page.goto(URL, timeout=60000)
                except Exception:
                    pass

        if not success:
            log("Failed to pass CAPTCHA automatically after maximum retries.")
            try:
                from captcha import handle_manual_captcha
                log("Falling back to manual CAPTCHA solving...")
                handle_manual_captcha(page)
                html_check = page.content()
                if len(parse_tenders_from_html(html_check, base_url=page.url or URL)) > 0:
                    success = True
            except Exception:
                pass

            if not success:
                browser.close()
                return []

        # 2. Extract Data & Paginate
        log("Extracting active tender listings from page...")
        html_content = page.content()

        try:
            with open("tenders.html", "w", encoding="utf-8") as f:
                f.write(html_content)
        except Exception as e:
            log(f"Warning: Could not save tenders.html: {e}")

        total_records = None
        match = re.search(r"Total\s*records\s*:\s*(\d+)", html_content, re.IGNORECASE)
        if match:
            total_records = int(match.group(1))
            log(f"Total active tender records reported by portal: {total_records}")

        page_num = 1
        seen_tender_keys = set()

        try:
            while True:
                current_page_tenders = parse_tenders_from_html(
                    html_content, base_url=page.url or URL
                )

                new_items = []
                for t in current_page_tenders:
                    key = t.get("Tender ID") or f"{t.get('S.No')}_{t.get('Title')}"
                    if key not in seen_tender_keys:
                        seen_tender_keys.add(key)
                        new_items.append(t)

                if not new_items:
                    log(f"Page {page_num}: No new tender rows found. Ending pagination.")
                    break

                log(f"Page {page_num}: Found {len(new_items)} active tender rows.")

                # If deep extraction is enabled, fetch detailed info for each tender
                for idx, tender in enumerate(new_items, 1):
                    # Check requested item limit
                    if limit and limit > 0 and len(tenders_list) >= limit:
                        log(f"Reached requested limit of {limit} tenders.")
                        break

                    t_id = tender.get("Tender ID") or "Tender"
                    t_title = tender.get("Title") or ""
                    short_title = (t_title[:45] + "...") if len(t_title) > 45 else t_title

                    if extract_deep and tender.get("Link"):
                        log(f"[{len(tenders_list) + 1}] Extracting deep nested details for {t_id} ('{short_title}')...")
                        try:
                            detail_page = context.new_page()
                            detail_page.goto(tender["Link"], timeout=30000)
                            detail_page.wait_for_timeout(1500)

                            deep_details = parse_tender_detail_page(
                                detail_page.content(), base_url=detail_page.url
                            )

                            # Merge all deep nested details
                            tender.update({
                                "basic_details": deep_details.get("basic_details", {}),
                                "payment_instruments": deep_details.get("payment_instruments", []),
                                "covers": deep_details.get("covers", []),
                                "tender_fee_details": deep_details.get("tender_fee_details", {}),
                                "emd_fee_details": deep_details.get("emd_fee_details", {}),
                                "work_item_details": deep_details.get("work_item_details", {}),
                                "critical_dates": deep_details.get("critical_dates", {}),
                                "nit_documents": deep_details.get("nit_documents", []),
                                "work_item_documents": deep_details.get("work_item_documents", []),
                                "zip_download_url": deep_details.get("zip_download_url"),
                                "tender_inviting_authority": deep_details.get("tender_inviting_authority", {}),
                                "corrigenda": deep_details.get("corrigenda", [])
                            })

                            # Download attached documents if enabled
                            if download_docs:
                                log(f"Downloading attached documents for {t_id}...")
                                download_tender_documents(
                                    detail_page=detail_page,
                                    tender_id=t_id,
                                    parsed_details=tender,
                                    log_callback=log
                                )

                            detail_page.close()
                        except Exception as e:
                            log(f"Warning: Deep extraction failed for {t_id}: {e}")
                            try:
                                detail_page.close()
                            except Exception:
                                pass

                    tenders_list.append(tender)

                progress_total = f" / {limit}" if limit else (f" / {total_records}" if total_records else "")
                log(f"Total tenders extracted so far: {len(tenders_list)}{progress_total}.")

                if limit and limit > 0 and len(tenders_list) >= limit:
                    tenders_list = tenders_list[:limit]
                    log(f"Successfully reached requested limit of {limit} tenders.")
                    break

                if total_records and len(tenders_list) >= total_records:
                    log(f"Successfully collected all {total_records} records.")
                    break

                if target_pages and target_pages > 0 and page_num >= target_pages:
                    log(f"Reached configured limit of {target_pages} pages.")
                    break

                # Next page navigation
                next_btn = page.locator("a#loadNext, a[title='Load Next'], a:has-text('Next >')")
                if next_btn.count() == 0 or not next_btn.first.is_visible():
                    log("No next page link available ('Next >' not found). Reached final page.")
                    break

                prev_first_s_no = current_page_tenders[0]["S.No"] if current_page_tenders else None

                try:
                    with page.expect_navigation(wait_until="domcontentloaded", timeout=20000):
                        next_btn.first.click()
                except Exception:
                    try:
                        page.wait_for_load_state("domcontentloaded", timeout=10000)
                    except Exception:
                        pass

                time.sleep(1)

                for _ in range(5):
                    html_content = page.content()
                    check_tenders = parse_tenders_from_html(html_content, base_url=page.url or URL)
                    if check_tenders and check_tenders[0]["S.No"] != prev_first_s_no:
                        break
                    time.sleep(1)

                page_num += 1
                log(f"Reached page {page_num}...")

        except KeyboardInterrupt:
            log(f"Pagination interrupted by user. Returning {len(tenders_list)} tenders collected so far.")
        except Exception as e:
            log(f"Pagination stopped on page {page_num} due to: {e}")
        finally:
            browser.close()

    if limit and len(tenders_list) > limit:
        tenders_list = tenders_list[:limit]

    log(f"Completed scraping. Total active tenders extracted: {len(tenders_list)}")
    return tenders_list
