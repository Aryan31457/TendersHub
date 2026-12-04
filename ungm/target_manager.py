import json
import os
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Any, Optional

TARGET_FILE = Path(__file__).resolve().parent / "ungm_target_pipeline.json"

def load_targets() -> Dict[str, Dict[str, Any]]:
    """Loads target tenders dictionary from JSON file."""
    if not TARGET_FILE.exists():
        return {}
    try:
        with open(TARGET_FILE, "r", encoding="utf-8") as f:
            data = json.load(f)
            return data if isinstance(data, dict) else {}
    except Exception:
        return {}

def save_targets(targets: Dict[str, Dict[str, Any]]) -> bool:
    """Saves target tenders dictionary to JSON file."""
    try:
        with open(TARGET_FILE, "w", encoding="utf-8") as f:
            json.dump(targets, f, indent=4, ensure_ascii=False)
        return True
    except Exception:
        return False

def is_target(notice_id: str) -> bool:
    """Checks whether a notice ID is bookmarked as target."""
    targets = load_targets()
    return str(notice_id).strip() in targets

def get_target_info(notice_id: str) -> Optional[Dict[str, Any]]:
    """Gets target info dictionary for a given notice ID."""
    targets = load_targets()
    return targets.get(str(notice_id).strip())

def set_target_status(
    tender: Dict[str, Any],
    is_target_status: bool,
    stage: str = "⭐ Target Lead",
    notes: str = ""
) -> bool:
    """Sets or toggles the target/wishlist status of a tender with stage and notes."""
    targets = load_targets()
    nid = str(tender.get("Notice ID") or tender.get("notice_id") or "").strip()
    if not nid:
        return False

    if is_target_status:
        # Save tender copy with target metadata
        tender_copy = dict(tender)
        tender_copy["is_target"] = True
        tender_copy["target_stage"] = stage or "⭐ Target Lead"
        tender_copy["target_notes"] = notes or ""
        tender_copy["target_updated_at"] = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        targets[nid] = tender_copy
    else:
        if nid in targets:
            del targets[nid]

    return save_targets(targets)

def toggle_target(tender: Dict[str, Any], stage: str = "⭐ Target Lead", notes: str = "") -> bool:
    """Toggles target status for a tender."""
    nid = str(tender.get("Notice ID") or tender.get("notice_id") or "").strip()
    if not nid:
        return False
    currently_target = is_target(nid)
    return set_target_status(tender, not currently_target, stage=stage, notes=notes)

def get_target_list() -> List[Dict[str, Any]]:
    """Returns all bookmarked target tenders as a list."""
    targets = load_targets()
    return list(targets.values())

def get_target_count() -> int:
    """Returns count of active target tenders."""
    targets = load_targets()
    return len(targets)
