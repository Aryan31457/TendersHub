import json
import re
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
import requests
import urllib3
from bs4 import BeautifulSoup

urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

TOOLS_DIR = Path(__file__).resolve().parent

with open(TOOLS_DIR / "portals_list.json", "r", encoding="utf-8") as f:
    portals = json.load(f)

headers = {
    'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36',
    'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8',
    'Accept-Language': 'en-US,en;q=0.9'
}

def probe_portal(portal):
    url = portal['url']
    res = {
        'name': portal['name'],
        'original_url': url,
        'type': portal['type'],
        'status_code': None,
        'final_url': None,
        'is_gepnic': False,
        'gepnic_endpoint': None,
        'title': '',
        'engine_category': 'Unknown',
        'error': None
    }
    
    # Check main url or /nicgep/app
    session = requests.Session()
    session.verify = False
    
    try:
        r = session.get(url, headers=headers, timeout=12, allow_redirects=True)
        res['status_code'] = r.status_code
        res['final_url'] = r.url
        
        soup = BeautifulSoup(r.text, 'lxml')
        title = soup.title.string.strip() if soup.title and soup.title.string else ''
        res['title'] = title
        
        text = r.text
        # GePNIC signature check
        # GePNIC portals typically have:
        # - form action or link with "nicgep" or "eprocure"
        # - "eProcurement System Government of India" or "Government of"
        # - "Tender Search", "Active Tenders", "Tenders by Closing Date"
        # - script references like "nicgep" or apache tapestry "service=page"
        if (
            'nicgep' in text.lower() or 
            'tapestry' in text.lower() or 
            'FrontEndLatestActiveTenders' in text or 
            'DirectLink' in text or
            'gepnic' in text.lower() or
            'eprocure/app' in r.url or
            'nicgep/app' in r.url or
            ('eprocurement system' in title.lower() and 'tenders' in title.lower())
        ):
            res['is_gepnic'] = True
            res['engine_category'] = 'NIC_GePNIC'
            # Check if /nicgep/app or /eprocure/app works
            base = r.url.split('/nicgep/')[0].split('/eprocure/')[0].rstrip('/')
            # Try active tenders endpoint
            res['gepnic_endpoint'] = f"{base}/nicgep/app"
        else:
            # Let's see if appending /nicgep/app works
            try:
                base = url.rstrip('/')
                test_gep = session.get(f"{base}/nicgep/app", headers=headers, timeout=8, allow_redirects=True)
                if 'nicgep' in test_gep.text.lower() or 'tapestry' in test_gep.text.lower() or 'Latest Active Tenders' in test_gep.text:
                    res['is_gepnic'] = True
                    res['engine_category'] = 'NIC_GePNIC'
                    res['gepnic_endpoint'] = f"{base}/nicgep/app"
            except Exception:
                pass
                
        # Categorize other platforms
        if not res['is_gepnic']:
            if 'nprocure' in url or 'nprocure' in text.lower():
                res['engine_category'] = 'nProcure'
            elif 'kppp.karnataka' in url or 'kppp' in text.lower():
                res['engine_category'] = 'KPPP_Karnataka'
            elif 'apeprocurement' in url:
                res['engine_category'] = 'AP_eProcurement'
            elif 'telangana' in url:
                res['engine_category'] = 'Telangana_eProcurement'
            elif 'bihar' in url or 'eproc2' in url:
                res['engine_category'] = 'Bihar_eProc2'
            elif 'gem.gov.in' in url:
                res['engine_category'] = 'GeM_Government_eMarketplace'
            elif 'ireps.gov.in' in url:
                res['engine_category'] = 'IREPS_Indian_Railways'
            elif 'mstcecommerce' in url:
                res['engine_category'] = 'MSTC_eCommerce'
            elif 'ongc' in url:
                res['engine_category'] = 'ONGC_Tenders'
            elif 'gail' in url:
                res['engine_category'] = 'GAIL_Tenders'
            elif 'powergrid' in url:
                res['engine_category'] = 'PowerGrid_Tenders'
            elif 'sail' in url:
                res['engine_category'] = 'SAIL_Tenders'
            elif 'isro' in url:
                res['engine_category'] = 'ISRO_eProc'
            elif 'bsnl' in url:
                res['engine_category'] = 'BSNL_Tenders'
            elif 'nhpc' in url:
                res['engine_category'] = 'NHPC_Tenders'
            elif 'cgstate' in url:
                res['engine_category'] = 'Chhattisgarh_eProc'
            else:
                res['engine_category'] = 'Custom_Portal'

    except Exception as e:
        res['error'] = str(e)
        # Check if URL itself matches known GePNIC domains
        if any(x in url for x in ['tenders.gov.in', 'etenders.hry.nic.in', 'coalindiatenders.nic.in', 'iocletenders.nic.in', 'eprocurentpc.nic.in', 'eprocurebhel.co.in', 'eprocurebel.co.in', 'tendersodisha.gov.in', 'mahatenders.gov.in', 'wbtenders.gov.in', 'etender.up.nic.in', 'uktenders.gov.in']):
            res['is_gepnic'] = True
            res['engine_category'] = 'NIC_GePNIC'

    return res

results = []
print("Probing portals in parallel...")
with ThreadPoolExecutor(max_workers=10) as executor:
    futures = [executor.submit(probe_portal, p) for p in portals]
    for fut in as_completed(futures):
        r = fut.result()
        results.append(r)
        print(f"[{r['engine_category']}] {r['name']} ({r['original_url']}) -> Status: {r['status_code']} | Title: {r['title'][:40]}")

with open(TOOLS_DIR / "probe_results.json", "w", encoding="utf-8") as f:
    json.dump(results, f, indent=2)

print("\n--- Summary by Category ---")
cat_counts = {}
for r in results:
    cat = r['engine_category']
    cat_counts[cat] = cat_counts.get(cat, 0) + 1

for cat, count in sorted(cat_counts.items(), key=lambda x: -x[1]):
    print(f"{cat}: {count} portals")
