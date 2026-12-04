import json
from pathlib import Path
import requests
import urllib3
from bs4 import BeautifulSoup

urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

TOOLS_DIR = Path(__file__).resolve().parent

with open(TOOLS_DIR / "probe_results.json", "r", encoding="utf-8") as f:
    results = json.load(f)

# Inspect non-GePNIC portals
non_gepnic = [r for r in results if r['engine_category'] != 'NIC_GePNIC']

headers = {
    'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36',
    'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8'
}

print(f"Investigating {len(non_gepnic)} non-GePNIC or unconfirmed portals...")

details = []
for p in non_gepnic:
    url = p['original_url']
    info = {
        'name': p['name'],
        'url': url,
        'cat': p['engine_category'],
        'status': None,
        'tech_stack': [],
        'tender_links': [],
        'api_hints': []
    }
    try:
        r = requests.get(url, headers=headers, timeout=10, verify=False, allow_redirects=True)
        info['status'] = r.status_code
        info['final_url'] = r.url
        soup = BeautifulSoup(r.text, 'lxml')
        
        # Check title and meta
        info['title'] = soup.title.string.strip() if soup.title and soup.title.string else ''
        
        # Detect tech stack
        text_lower = r.text.lower()
        if 'asp.net' in text_lower or '__viewstate' in r.text:
            info['tech_stack'].append('ASP.NET WebForms')
        if 'wp-content' in text_lower:
            info['tech_stack'].append('WordPress')
        if 'drupal' in text_lower:
            info['tech_stack'].append('Drupal')
        if 'tapestry' in text_lower or 'nicgep' in text_lower:
            info['tech_stack'].append('NIC GePNIC Tapestry')
        if 'angular' in text_lower or 'ng-' in r.text or 'app-root' in r.text:
            info['tech_stack'].append('Angular/SPA')
        if 'react' in text_lower or '_next' in text_lower or 'id="root"' in r.text:
            info['tech_stack'].append('React SPA')
        if 'c1 india' in text_lower:
            info['tech_stack'].append('C1 India')
        if 'nextenders' in text_lower:
            info['tech_stack'].append('Nextenders')
        if 'ncode' in text_lower or 'nprocure' in text_lower:
            info['tech_stack'].append('(n)Code Solutions')
            
        # Find tender links
        for a in soup.find_all('a', href=True):
            h = a['href']
            t = a.get_text(strip=True).lower()
            if any(k in h.lower() or k in t for k in ['tender', 'bid', 'procurement', 'auction']):
                if len(info['tender_links']) < 5:
                    info['tender_links'].append({'text': a.get_text(strip=True)[:40], 'href': h})
                    
        details.append(info)
    except Exception as e:
        info['error'] = str(e)
        details.append(info)

print(json.dumps(details, indent=2))

with open(TOOLS_DIR / "non_gepnic_analysis.json", "w", encoding="utf-8") as f:
    json.dump(details, f, indent=2)
