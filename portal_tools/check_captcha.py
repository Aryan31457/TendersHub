import json
from pathlib import Path

TOOLS_DIR = Path(__file__).resolve().parent

# Load catalog
with open(TOOLS_DIR / "portals_list.json", "r", encoding="utf-8") as f:
    portals = json.load(f)

# Group by CAPTCHA requirements
captcha_required = []
captcha_optional_or_conditional = []
no_captcha = []

# NIC GePNIC portals (39 portals)
# Search gate: Alphanumeric CAPTCHA is mandatory on the search form to list active tenders!
# Download gate: DocDownCaptcha is mandatory to download NIT PDFs and Work Item packets!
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

# Non-GePNIC portals
# Nextenders/C1/Vayamtech (4 portals): AP, Telangana, Bihar, Gujarat (nProcure) -> search & login have CAPTCHAs
# IREPS (1 portal): search and document download have CAPTCHAs
# GeM (1 portal): Public bids listing has NO CAPTCHA
# Karnataka KPPP (1 portal): Public API has NO CAPTCHA
# PSU custom portals (7 portals):
# - ONGC (SAP SRM portal - dynamic session/captcha for vendor search)
# - PowerGrid (PRANIT - captcha on search)
# - MSTC (captcha on e-tender login/search)
# - GAIL, BSNL, ISRO, NHPC: Direct public notice HTML tables, NO CAPTCHA for reading public notices.

for p in portals:
    u = p['url'].lower()
    name = p['name']
    
    is_gep = any(gh in u for gh in gepnic_hosts)
    if is_gep:
        captcha_required.append({
            'name': name,
            'url': p['url'],
            'pattern': 'NIC_GePNIC',
            'search_gate': 'Yes (Mandatory Alphanumeric)',
            'download_gate': 'Yes (DocDownCaptcha)'
        })
    elif any(x in u for x in ['apeprocurement', 'telangana', 'eproc2.bihar', 'nprocure', 'ireps']):
        captcha_required.append({
            'name': name,
            'url': p['url'],
            'pattern': 'Nextenders / Vayamtech / IREPS',
            'search_gate': 'Yes (Conditional / Filter Gate)',
            'download_gate': 'Yes (Verification Gate)'
        })
    elif any(x in u for x in ['ongc', 'powergrid', 'mstc']):
        captcha_optional_or_conditional.append({
            'name': name,
            'url': p['url'],
            'pattern': 'PSU Enterprise ERP',
            'search_gate': 'Yes (Session / Vendor search)',
            'download_gate': 'Vendor Login Protected'
        })
    else: # GeM, KPPP, ISRO, BSNL, NHPC, GAIL
        no_captcha.append({
            'name': name,
            'url': p['url'],
            'pattern': 'Open Public API / HTML Table',
            'search_gate': 'No (Direct Public Access)',
            'download_gate': 'No (Direct Download Link)'
        })

print(f"Total portals: {len(portals)}")
print(f"Mandatory CAPTCHA Solver Required: {len(captcha_required)} portals")
print(f"Conditional / ERP CAPTCHA: {len(captcha_optional_or_conditional)} portals")
print(f"No CAPTCHA Required (Open APIs / Public HTML): {len(no_captcha)} portals")

with open(TOOLS_DIR / "captcha_analysis.json", "w", encoding="utf-8") as f:
    json.dump({
        'mandatory_captcha_count': len(captcha_required),
        'conditional_captcha_count': len(captcha_optional_or_conditional),
        'no_captcha_count': len(no_captcha),
        'mandatory_captcha_portals': captcha_required,
        'conditional_captcha_portals': captcha_optional_or_conditional,
        'no_captcha_portals': no_captcha
    }, f, indent=2)
