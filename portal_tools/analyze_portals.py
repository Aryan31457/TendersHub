import os
import json
from pathlib import Path
import pandas as pd
import requests
import urllib3

urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

TOOLS_DIR = Path(__file__).resolve().parent
excel_path = TOOLS_DIR.parent / "master" / "India_Tender_Portals.xlsx"

# Sheet 1: Central
df_central = pd.read_excel(excel_path, sheet_name='Central')
df_central = df_central.dropna(subset=['URL'])
central_list = []
for _, row in df_central.iterrows():
    u = str(row.get('URL')).strip()
    if u.startswith('http'):
        central_list.append({
            'source_sheet': 'Central',
            'name': str(row.get('Organisation / Portal')).strip(),
            'url': u,
            'type': str(row.get('Type')).strip(),
            'remarks': str(row.get('Remarks')).strip() if pd.notna(row.get('Remarks')) else ''
        })

# Sheet 2: States and UTs
df_states = pd.read_excel(excel_path, sheet_name='States and UTs')
df_states = df_states.dropna(subset=['URL'])
states_list = []
for _, row in df_states.iterrows():
    u = str(row.get('URL')).strip()
    if u.startswith('http'):
        states_list.append({
            'source_sheet': 'States and UTs',
            'name': str(row.get('State / UT')).strip(),
            'url': u,
            'type': str(row.get('Type')).strip(),
            'remarks': str(row.get('Remarks')).strip() if pd.notna(row.get('Remarks')) else ''
        })

# Sheet 3: other
df_other = pd.read_excel(excel_path, sheet_name='other', header=None)
other_list = []
for _, row in df_other.iterrows():
    u = str(row[2]).strip() if pd.notna(row[2]) else ''
    if u.startswith('http'):
        other_list.append({
            'source_sheet': 'other',
            'name': str(row[1]).strip() if pd.notna(row[1]) else '',
            'url': u,
            'type': str(row[3]).strip() if len(row) > 3 and pd.notna(row[3]) else '',
            'remarks': str(row[4]).strip() if len(row) > 4 and pd.notna(row[4]) else ''
        })

all_portals = central_list + states_list + other_list
print(f"Total entries loaded: {len(all_portals)}")

# Deduplicate by URL
unique_portals = {}
for p in all_portals:
    clean_url = p['url'].rstrip('/')
    if clean_url not in unique_portals:
        unique_portals[clean_url] = p
    else:
        # merge remarks/info
        if p['remarks'] and p['remarks'] not in unique_portals[clean_url]['remarks']:
            unique_portals[clean_url]['remarks'] += f"; {p['remarks']}"

print(f"Unique portals: {len(unique_portals)}")

with open(TOOLS_DIR / "portals_list.json", "w", encoding="utf-8") as f:
    json.dump(list(unique_portals.values()), f, indent=2)

for i, (u, p) in enumerate(unique_portals.items(), 1):
    print(f"{i:2d}. [{p['source_sheet']}] {p['name']} -> {p['url']} | Type: {p['type']} | Remarks: {p['remarks']}")
