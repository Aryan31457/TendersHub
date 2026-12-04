import json
from pathlib import Path
import pandas as pd

TOOLS_DIR = Path(__file__).resolve().parent

with open(TOOLS_DIR / "probe_results.json", "r", encoding="utf-8") as f:
    probes = json.load(f)

# Also inspect manual classifications based on remarks & URLs
gepnic_hosts = [
    'etenders.gov.in', 'defproc.gov.in', 'coalindiatenders.nic.in', 'iocletenders.nic.in',
    'eprocurentpc.nic.in', 'eprocurebhel.co.in', 'eprocurebel.co.in', 'arunachaltenders.gov.in',
    'assamtenders.gov.in', 'eprocure.goa.gov.in', 'etenders.hry.nic.in', 'hptenders.gov.in',
    'jharkhandtenders.gov.in', 'etenders.kerala.gov.in', 'mptenders.gov.in', 'mahatenders.gov.in',
    'meghalayatenders.gov.in', 'mizoramtenders.gov.in', 'nagalandtenders.gov.in', 'tendersodisha.gov.in',
    'eproc.punjab.gov.in', 'eproc.rajasthan.gov.in', 'sikkimtender.gov.in', 'tntenders.gov.in',
    'tripuratenders.gov.in', 'etender.up.nic.in', 'uktenders.gov.in', 'wbtenders.gov.in',
    'etenders.chd.nic.in', 'ddtenders.gov.in', 'govtprocurement.delhi.gov.in', 'jktenders.gov.in',
    'tenders.ladakh.gov.in', 'tendersutl.gov.in', 'pudutenders.gov.in', 'manipurtenders.gov.in',
    'eprocure.andaman.gov.in', 'eproc.cgstate.gov.in', 'sailtenders.co.in'
]

groups = {
    'Pattern 1: NIC GePNIC (National & State eProcurement System)': [],
    'Pattern 2: C1 India / Nextenders / Vayamtech State Portals': [],
    'Pattern 3: State Digital Platform - Karnataka KPPP': [],
    'Pattern 4: Central Marketplace - GeM (Government e-Marketplace)': [],
    'Pattern 5: Indian Railways - IREPS (CRIS)': [],
    'Pattern 6: PSU Custom/ERP Portals (ONGC, GAIL, PowerGrid, BSNL, ISRO, NHPC, MSTC)': []
}

for p in probes:
    url = p['original_url']
    name = p['name']
    matched_gep = False
    for gh in gepnic_hosts:
        if gh in url:
            groups['Pattern 1: NIC GePNIC (National & State eProcurement System)'].append(p)
            matched_gep = True
            break
    if matched_gep:
        continue
        
    if any(k in url for k in ['apeprocurement.gov.in', 'tender.telangana.gov.in', 'eproc2.bihar.gov.in', 'nprocure.com']):
        groups['Pattern 2: C1 India / Nextenders / Vayamtech State Portals'].append(p)
    elif 'kppp.karnataka.gov.in' in url:
        groups['Pattern 3: State Digital Platform - Karnataka KPPP'].append(p)
    elif 'gem.gov.in' in url:
        groups['Pattern 4: Central Marketplace - GeM (Government e-Marketplace)'].append(p)
    elif 'ireps.gov.in' in url:
        groups['Pattern 5: Indian Railways - IREPS (CRIS)'].append(p)
    else:
        groups['Pattern 6: PSU Custom/ERP Portals (ONGC, GAIL, PowerGrid, BSNL, ISRO, NHPC, MSTC)'].append(p)

print("=== PATTERN BREAKDOWN ===")
for g, items in groups.items():
    print(f"\n{g} (Count: {len(items)})")
    for it in items:
        print(f"  - {it['name']}: {it['original_url']}")

with open(TOOLS_DIR / "pattern_groups.json", "w", encoding="utf-8") as f:
    json.dump(groups, f, indent=2)
