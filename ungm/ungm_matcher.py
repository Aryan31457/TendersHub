import json
import re
import difflib
from pathlib import Path
from typing import Dict, Any, List, Tuple, Optional

try:
    from rapidfuzz import fuzz
    RAPIDFUZZ_AVAILABLE = True
except ImportError:
    RAPIDFUZZ_AVAILABLE = False

CUSTOM_KEYWORDS_PATH = Path(__file__).resolve().parent / "ungm_custom_keywords.json"


class UNGMKeywordMatcher:
    """
    High-Precision Similarity Matching Engine for UNGM United Nations Procurement Notices.
    Modeled on Master_Scraper's ConsIntKeywordMatcher.
    
    Features:
      - Rigorous physical/civil/logistics negative filter to eliminate false positives
      - RapidFuzz multi-token phrase similarity matching (threshold >= 82%)
      - Word-boundary and case-aware acronym matching (LIMS, HIMS, EMR, PACS, ERP, AI, etc.)
      - Clear separation into:
          * High Match (Strictly qualified IT, Healthcare Systems, AI, and Software Bids)
          * Low Match (Exploratory / Partial / Advisory / Evaluation domain leads)
          * All Tenders (Unfiltered catalog)
    """

    def __init__(self, high_threshold: float = 82.0, low_threshold: float = 50.0, custom_path: Optional[Path] = None):
        self.high_threshold = high_threshold
        self.low_threshold = low_threshold
        self.custom_path = Path(custom_path or CUSTOM_KEYWORDS_PATH)

        # Negative suppression patterns (civil works, non-IT physical supplies, building maintenance)
        self.negative_patterns = [
            r"\b(general building maintenance|civil work|masonry|painting work|plumbing work|carpentry)\b",
            r"\b(drainage|culvert|pipeline|borewell|asphalt|bitumen|road repair|paving block)\b",
            r"\b(denrees alimentaires|food supply|food ration|foods|canteen|catering services|rations)\b",
            r"\b(animal vaccines|cbpp|ccpp|malla|agricultural seeds|tractor|irrigation canal|aquaculture)\b",
            r"\b(ground handling services|cargo handling|passenger transport|vehicle hiring|taxi hiring)\b",
            r"\b(event management|event project management|tentage|stage setup|chairs|furniture|stationery)\b",
            r"\b(legal services|notary services|litigation)\b",
            r"\b(security guard|physical guarding|unarmed guard|patrol services)\b",
            r"\b(laundry services|linen washing|cleaning services|janitorial services|garbage disposal)\b",
            r"\b(diesel generator|dg set|transformer maintenance|substation maintenance)\b"
        ]

        # Positive IT/Digital anchors that override negative suppression
        self.positive_anchors = [
            "software", "portal", "system integrator", "cloud", "ai", "artificial intelligence",
            "machine learning", "generative ai", "agentic ai", "analytics", "algorithm",
            "digitisation", "digitization", "lims", "hmis", "hims", "emr", "ehr", "abdm",
            "abha", "fhir", "uhi", "pacs", "ris", "his", "fwa", "idp", "ocr", "icr", "docinsight",
            "laboratory information", "hospital information", "it solution", "it service",
            "database", "platform", "cybersecurity", "telemedicine", "data warehouse"
        ]

        # High-confidence built-in rules taxonomy
        self.base_rules: List[Dict[str, Any]] = [
            # 1. Digital Health & Hospital Systems (CIPHR Focus)
            {"keyword": "Laboratory Information Management System", "acronym": "LIMS", "product": "🏥 CIPHR (Healthcare / LIMS)", "tier": 1},
            {"keyword": "LIMS", "acronym": "LIMS", "product": "🏥 CIPHR (Healthcare / LIMS)", "tier": 1, "is_acronym": True},
            {"keyword": "Hospital Information Management System", "acronym": "HIMS", "product": "🏥 CIPHR (Healthcare / HIS)", "tier": 1},
            {"keyword": "HMIS", "acronym": "HMIS", "product": "🏥 CIPHR (Healthcare / HMIS)", "tier": 1, "is_acronym": True},
            {"keyword": "HIMS", "acronym": "HIMS", "product": "🏥 CIPHR (Healthcare / HIMS)", "tier": 1, "is_acronym": True},
            {"keyword": "Hospital Information System", "acronym": "HIS", "product": "🏥 CIPHR (Healthcare / HIS)", "tier": 1},
            {"keyword": "Electronic Medical Record", "acronym": "EMR", "product": "🏥 CIPHR (Healthcare / EMR)", "tier": 1},
            {"keyword": "Electronic Health Record", "acronym": "EHR", "product": "🏥 CIPHR (Healthcare / EHR)", "tier": 1},
            {"keyword": "Picture Archiving and Communication System", "acronym": "PACS", "product": "🏥 CIPHR (Healthcare / Imaging)", "tier": 1},
            {"keyword": "PACS", "acronym": "PACS", "product": "🏥 CIPHR (Healthcare / Imaging)", "tier": 2, "is_acronym": True},
            {"keyword": "Radiology Information System", "acronym": "RIS", "product": "🏥 CIPHR (Healthcare / RIS)", "tier": 1},
            {"keyword": "Clinical Decision Support", "acronym": "CDSS", "product": "🏥 CIPHR (Healthcare / Clinical)", "tier": 1},
            {"keyword": "Telemedicine Platform", "acronym": "Telehealth", "product": "🏥 CIPHR (Healthcare / Telemedicine)", "tier": 1},
            {"keyword": "Health Informatics", "acronym": "Health IT", "product": "🏥 CIPHR (Healthcare IT)", "tier": 1},
            {"keyword": "Health Information Exchange", "acronym": "HIE", "product": "🏥 CIPHR (Healthcare / Interoperability)", "tier": 1},
            {"keyword": "Digital Health Platform", "acronym": "Digital Health", "product": "🏥 CIPHR (Healthcare IT)", "tier": 1},
            {"keyword": "Health Data Repository", "acronym": "HDR", "product": "🏥 CIPHR (Healthcare Data)", "tier": 1},
            {"keyword": "Healthcare Analytics", "acronym": "Health Analytics", "product": "🏥 CIPHR (Healthcare Analytics)", "tier": 1},
            {"keyword": "FHIR Integration", "acronym": "FHIR", "product": "🏥 CIPHR (Healthcare / Interoperability)", "tier": 1},
            {"keyword": "Pharmacy Management System", "acronym": "Pharmacy ERP", "product": "🏥 CIPHR (Healthcare / Pharmacy)", "tier": 1},
            {"keyword": "Blood Bank Management System", "acronym": "BBMS", "product": "🏥 CIPHR (Healthcare / Blood Bank)", "tier": 1},
            {"keyword": "Diagnostic Information System", "acronym": "DIS", "product": "🏥 CIPHR (Healthcare / Diagnostics)", "tier": 1},
            {"keyword": "Hospital ERP", "acronym": "ERP", "product": "🏥 CIPHR (Healthcare / ERP)", "tier": 1},
            {"keyword": "Medical Diagnostics Software", "acronym": "Diagnostics", "product": "🏥 CIPHR (Healthcare / Software)", "tier": 1},

            # 2. Claims Automation, DocInsight & Underwriting (ConsintIQ / DocInsight Focus)
            {"keyword": "Claims Management System", "acronym": "Claims IT", "product": "📑 ConsintIQ (Claims Automation)", "tier": 1},
            {"keyword": "Claims Processing Software", "acronym": "Claims AI", "product": "📑 ConsintIQ (Claims Automation)", "tier": 1},
            {"keyword": "Claims Automation", "acronym": "Claims AI", "product": "📑 ConsintIQ (Claims Automation)", "tier": 1},
            {"keyword": "Automated Claims Processing", "acronym": "Claims AI", "product": "📑 ConsintIQ (Claims Automation)", "tier": 1},
            {"keyword": "Health Insurance Claims Management", "acronym": "Claims IT", "product": "📑 ConsintIQ (Insurance Claims)", "tier": 1},
            {"keyword": "Health Insurance Adjudication", "acronym": "TPA Adjudication", "product": "📑 ConsintIQ (Insurance Claims)", "tier": 1},
            {"keyword": "Intelligent Document Processing", "acronym": "IDP", "product": "📄 DocInsight (Document AI)", "tier": 1},
            {"keyword": "Document Processing AI", "acronym": "OCR AI", "product": "📄 DocInsight (Document AI)", "tier": 1},
            {"keyword": "Document Digitization", "acronym": "Digitization", "product": "📄 DocInsight (Document AI)", "tier": 1},
            {"keyword": "Automated Medical Reimbursement", "acronym": "Reimbursement", "product": "📑 ConsintIQ (Claims Automation)", "tier": 1},
            {"keyword": "Revenue Cycle Management", "acronym": "RCM", "product": "📑 ConsintIQ (Healthcare Billing)", "tier": 1},

            # 3. Fraud Detection, Risk & Audit (ConsintRisk Focus)
            {"keyword": "Fraud Detection System", "acronym": "Anti-Fraud", "product": "🛡️ ConsintRisk (Fraud & Risk)", "tier": 1},
            {"keyword": "Fraud Waste and Abuse", "acronym": "FWA", "product": "🛡️ ConsintRisk (FWA Analytics)", "tier": 1},
            {"keyword": "FWA Analytics", "acronym": "FWA", "product": "🛡️ ConsintRisk (FWA Analytics)", "tier": 1},
            {"keyword": "Anomaly Detection Platform", "acronym": "Anomaly AI", "product": "🛡️ ConsintRisk (Risk Analytics)", "tier": 1},
            {"keyword": "Risk Assessment Platform", "acronym": "Risk IT", "product": "🛡️ ConsintRisk (Risk Management)", "tier": 1},
            {"keyword": "Risk Analytics", "acronym": "Risk IT", "product": "🛡️ ConsintRisk (Risk Analytics)", "tier": 1},
            {"keyword": "Compliance Monitoring System", "acronym": "Compliance IT", "product": "🛡️ ConsintRisk (Compliance)", "tier": 1},
            {"keyword": "Forensic Data Analytics", "acronym": "Forensic IT", "product": "🛡️ ConsintRisk (Audit Analytics)", "tier": 1},
            {"keyword": "Audit Management System", "acronym": "Audit IT", "product": "🛡️ ConsintRisk (Audit Software)", "tier": 1},

            # 4. Enterprise IT, Platforms & Agentic AI
            {"keyword": "Software Development Services", "acronym": "Software Dev", "product": "💻 Digital Platforms & IT", "tier": 1},
            {"keyword": "Custom Software Application", "acronym": "App Dev", "product": "💻 Digital Platforms & IT", "tier": 1},
            {"keyword": "Digital Platform Development", "acronym": "Digital Platform", "product": "💻 Digital Platforms & IT", "tier": 1},
            {"keyword": "Cloud Migration Services", "acronym": "Cloud", "product": "💻 Digital Platforms & IT", "tier": 1},
            {"keyword": "Enterprise Resource Planning", "acronym": "ERP", "product": "💻 Digital Platforms & IT", "tier": 1},
            {"keyword": "Database Management System", "acronym": "DBMS", "product": "💻 Digital Platforms & IT", "tier": 1},
            {"keyword": "Artificial Intelligence Solution", "acronym": "AI Solution", "product": "🤖 Agentic AI & Analytics", "tier": 1},
            {"keyword": "Artificial Intelligence Healthcare", "acronym": "AI Health", "product": "🤖 Agentic AI & Analytics", "tier": 1},
            {"keyword": "Generative AI Healthcare", "acronym": "GenAI", "product": "🤖 Agentic AI & Analytics", "tier": 1},
            {"keyword": "Agentic AI", "acronym": "Agentic AI", "product": "🤖 Agentic AI & Analytics", "tier": 1},
            {"keyword": "Machine Learning Platform", "acronym": "ML Platform", "product": "🤖 Agentic AI & Analytics", "tier": 1},
            {"keyword": "Business Intelligence Platform", "acronym": "BI Analytics", "product": "🤖 Agentic AI & Analytics", "tier": 1},
            {"keyword": "Data Analytics Platform", "acronym": "Data Platform", "product": "🤖 Agentic AI & Analytics", "tier": 1},
            {"keyword": "Cybersecurity Solution", "acronym": "Cybersecurity", "product": "💻 Digital Platforms & IT", "tier": 1},
            {"keyword": "Mobile Application Development", "acronym": "Mobile App", "product": "💻 Digital Platforms & IT", "tier": 1},
            {"keyword": "API Gateway Integration", "acronym": "API Integration", "product": "💻 Digital Platforms & IT", "tier": 1},
        ]

        # Low similarity / exploratory domain keywords (for Low Match classification)
        self.exploratory_keywords = [
            "information technology", "it infrastructure", "telecommunication", "data management",
            "digitization", "digitisation", "technical advisory", "evaluation services",
            "assessment study", "research survey", "statistical analysis", "monitoring and evaluation",
            "imaging system", "automated system", "hardware supply", "medical equipment",
            "diagnostic equipment", "laboratory supplies", "consultancy services"
        ]

        self.rules: List[Dict[str, Any]] = []
        self.reload_rules()

    def load_custom_keywords(self) -> List[Dict[str, Any]]:
        if not self.custom_path.exists():
            return []
        try:
            with open(self.custom_path, "r", encoding="utf-8") as f:
                data = json.load(f)
                return data if isinstance(data, list) else []
        except Exception:
            return []

    def reload_rules(self):
        """Rebuilds rules list from built-in taxonomy + custom JSON keywords."""
        combined: List[Dict[str, Any]] = []
        seen = set()
        for r in self.base_rules:
            kw_l = r["keyword"].strip().lower()
            if kw_l and kw_l not in seen:
                seen.add(kw_l)
                entry = dict(r)
                entry["source"] = "Built-in"
                combined.append(entry)

        for r in self.load_custom_keywords():
            kw = str(r.get("keyword", "")).strip()
            if not kw or kw.lower() in seen:
                continue
            seen.add(kw.lower())
            combined.append({
                "keyword": kw,
                "acronym": str(r.get("acronym") or kw).strip(),
                "product": str(r.get("product") or "🤖 Agentic AI & Analytics").strip(),
                "tier": int(r.get("tier", 1)),
                "is_acronym": bool(r.get("is_acronym", False)),
                "source": "Custom",
            })

        self.rules = combined

    def add_custom_keyword(
        self,
        keyword: str,
        acronym: str = "",
        product: str = "🏥 CIPHR (Healthcare IT)",
        tier: int = 1,
        is_acronym: bool = False,
    ) -> bool:
        kw = keyword.strip()
        if not kw:
            return False
        custom = self.load_custom_keywords()
        custom = [c for c in custom if str(c.get("keyword", "")).strip().lower() != kw.lower()]
        custom.append({
            "keyword": kw,
            "acronym": (acronym or kw).strip(),
            "product": product.strip(),
            "tier": int(tier),
            "is_acronym": bool(is_acronym),
        })
        self.custom_path.parent.mkdir(parents=True, exist_ok=True)
        with open(self.custom_path, "w", encoding="utf-8") as f:
            json.dump(custom, f, indent=2, ensure_ascii=False)
        self.reload_rules()
        return True

    def remove_custom_keyword(self, keyword: str) -> bool:
        kw_l = keyword.strip().lower()
        custom = self.load_custom_keywords()
        updated = [c for c in custom if str(c.get("keyword", "")).strip().lower() != kw_l]
        if len(updated) == len(custom):
            return False
        with open(self.custom_path, "w", encoding="utf-8") as f:
            json.dump(updated, f, indent=2, ensure_ascii=False)
        self.reload_rules()
        return True

    def _calc_similarity(self, s1: str, s2: str) -> float:
        """Calculates token-set similarity between two strings."""
        if RAPIDFUZZ_AVAILABLE:
            return float(fuzz.token_set_ratio(s1, s2))
        else:
            return float(difflib.SequenceMatcher(None, s1.lower(), s2.lower()).ratio() * 100.0)

    def _match_acronym(self, acronym: str, text: str) -> Tuple[bool, float, str]:
        """Case-aware word boundary match for acronyms (LIMS, HIMS, EMR, ERP, etc.)."""
        # Exact word boundary search
        m = re.search(rf"\b{re.escape(acronym)}\b", text)
        if m:
            return True, 100.0, m.group(0)
        return False, 0.0, ""

    def _match_phrase(self, keyword: str, text: str, threshold: float) -> Tuple[bool, float, str]:
        """Multi-token similarity match with token coverage enforcement."""
        text_lower = text.lower()
        kw_lower = keyword.lower()

        # 1. Exact boundary regex match
        escaped = re.escape(kw_lower).replace(r"\ ", r"\s+")
        m = re.search(rf"\b{escaped}\b", text_lower)
        if m:
            return True, 100.0, m.group(0)

        # 2. Token coverage check (at least 80% of keyword words must appear)
        stop_words = {"for", "and", "the", "in", "of", "to", "at", "a", "an", "on", "with"}
        kw_tokens = [w for w in re.split(r"[\s\-_/]+", kw_lower) if len(w) >= 2 and w not in stop_words]
        if not kw_tokens:
            kw_tokens = kw_lower.split()

        text_words = re.findall(r"\b\w+\b", text_lower)
        if not text_words:
            return False, 0.0, ""

        matched_tokens = sum(
            1 for kt in kw_tokens
            if any(tw == kt or (RAPIDFUZZ_AVAILABLE and fuzz.ratio(kt, tw) >= 85.0) for tw in text_words)
        )
        token_coverage = matched_tokens / len(kw_tokens)
        if token_coverage < 0.75:
            return False, 0.0, ""

        # 3. Sliding window token-set ratio
        kw_len = len(kw_tokens)
        best_sim = 0.0
        best_window = ""
        for wsize in [kw_len, kw_len + 1, kw_len + 2]:
            for i in range(len(text_words) - wsize + 1):
                window = " ".join(text_words[i:i + wsize])
                sim = self._calc_similarity(kw_lower, window)
                if sim > best_sim:
                    best_sim = sim
                    best_window = window

        if best_sim >= threshold:
            return True, round(best_sim, 1), best_window

        return False, 0.0, ""

    def evaluate_notice(self, tender: Dict[str, Any]) -> Dict[str, Any]:
        """
        Evaluates a UNGM tender notice using Master_Scraper style similarity matching.
        
        Returns:
            dict containing:
              - match_level: 'HIGH', 'LOW', or 'NONE'
              - is_matched: bool (True only for genuine HIGH matches)
              - is_low_similarity: bool (True for exploratory LOW matches)
              - relevance_score: float/int
              - matched_solution: str
              - matched_keywords: list of str with similarity %
              - matched_records: list of match details
        """
        title = str(tender.get("Title") or tender.get("title") or "")
        agency = str(tender.get("Agency") or tender.get("agency") or "")
        desc = str(tender.get("description") or "")
        ref = str(tender.get("Reference") or tender.get("reference") or "")
        ntype = str(tender.get("Notice Type") or tender.get("notice_type") or "")

        combined_text = f"{title} {desc} {ntype} {ref}".strip()
        combined_lower = combined_text.lower()

        # 1. Negative Suppression Check
        has_positive_anchor = any(
            re.search(rf"\b{re.escape(anchor)}\b", combined_lower)
            for anchor in self.positive_anchors
        )

        if not has_positive_anchor:
            for neg_pattern in self.negative_patterns:
                if re.search(neg_pattern, combined_lower, re.I):
                    return {
                        "match_level": "NONE",
                        "is_matched": False,
                        "is_low_similarity": False,
                        "relevance_score": 0,
                        "highest_tier": None,
                        "matched_solution": "Non-IT / General Goods",
                        "matched_keywords": [],
                        "matched_records": [],
                        "reason": f"Suppressed by negative pattern: {neg_pattern}"
                    }

        # 2. High-Confidence Rule Matching (RapidFuzz >= 82% or exact acronym)
        matched_records = []
        seen_keywords = set()
        total_score = 0.0

        for rule in self.rules:
            kw = rule["keyword"]
            if kw in seen_keywords:
                continue

            if rule.get("is_acronym"):
                # Acronym match with word boundary
                matched, sim, seg = self._match_acronym(kw, combined_text)
            else:
                matched, sim, seg = self._match_phrase(kw, combined_text, self.high_threshold)

            if matched:
                seen_keywords.add(kw)
                scaled_score = round(10.0 * (sim / 100.0), 1)
                total_score += scaled_score
                matched_records.append({
                    "keyword": kw,
                    "product": rule["product"],
                    "similarity": sim,
                    "matched_segment": seg,
                    "tier": rule.get("tier", 1)
                })

        # If high-confidence matches found
        if matched_records:
            best_match = max(matched_records, key=lambda x: x["similarity"])
            top_solution = best_match["product"]
            kw_tags = [f"{m['keyword']} ({m['similarity']:.0f}%)" for m in matched_records]
            calc_score = min(100, int(total_score * 10))

            return {
                "match_level": "HIGH",
                "is_matched": True,
                "is_low_similarity": False,
                "relevance_score": max(85, calc_score),
                "highest_tier": 1,
                "matched_solution": top_solution,
                "matched_keywords": kw_tags,
                "matched_records": matched_records
            }

        # 3. Low-Confidence / Exploratory Lead Matching (50% <= similarity < 82% or domain terms)
        low_sim_records = []
        for rule in self.rules:
            kw = rule["keyword"]
            if rule.get("is_acronym"):
                continue
            matched, sim, seg = self._match_phrase(kw, combined_text, self.low_threshold)
            if matched and sim < self.high_threshold:
                low_sim_records.append({
                    "keyword": kw,
                    "product": rule["product"],
                    "similarity": sim,
                    "matched_segment": seg
                })

        # Also check general exploratory keywords
        for exp_kw in self.exploratory_keywords:
            if re.search(rf"\b{re.escape(exp_kw)}\b", combined_lower):
                low_sim_records.append({
                    "keyword": exp_kw.title(),
                    "product": "🔍 Domain / Advisory Lead",
                    "similarity": 70.0,
                    "matched_segment": exp_kw
                })
                break

        if low_sim_records:
            kw_tags = [f"{m['keyword']} ({m['similarity']:.0f}%)" for m in low_sim_records[:3]]
            return {
                "match_level": "LOW",
                "is_matched": False,
                "is_low_similarity": True,
                "relevance_score": int(max(m["similarity"] for m in low_sim_records)),
                "highest_tier": 2,
                "matched_solution": "🔍 Potential Domain Lead",
                "matched_keywords": kw_tags,
                "matched_records": low_sim_records
            }

        return {
            "match_level": "NONE",
            "is_matched": False,
            "is_low_similarity": False,
            "relevance_score": 0,
            "highest_tier": 3,
            "matched_solution": "General UN Procurement",
            "matched_keywords": [],
            "matched_records": []
        }
