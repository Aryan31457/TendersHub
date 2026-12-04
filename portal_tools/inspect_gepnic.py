import requests, urllib3
from bs4 import BeautifulSoup
urllib3.disable_warnings()

# Let's inspect etenders.gov.in and mahatenders.gov.in
for base in ['https://etenders.gov.in/eprocure/app', 'https://mahatenders.gov.in/nicgep/app']:
    url = f"{base}?page=FrontEndLatestActiveTenders&service=page"
    r = requests.get(url, headers={'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64)'}, verify=False)
    soup = BeautifulSoup(r.text, 'lxml')
    print("="*60)
    print("URL:", url)
    print("Status:", r.status_code)
    print("Title:", soup.title.text.strip() if soup.title else '')
    
    # Check tables
    tables = soup.find_all('table')
    print(f"Total tables: {len(tables)}")
    for i, t in enumerate(tables):
        t_id = t.get('id', '')
        t_cls = t.get('class', [])
        rows = t.find_all('tr')
        if len(rows) > 1:
            print(f"  Table {i}: id='{t_id}', class={t_cls}, rows={len(rows)}")
            # print first row header
            headers = [th.get_text(strip=True) for th in rows[0].find_all(['th', 'td'])]
            print(f"    Headers: {headers[:6]}")
