import csv
import hashlib
import io
import json
import os
import re
import urllib.error
import urllib.request
from collections import Counter, defaultdict
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse

APP_DIR = Path(__file__).resolve().parent
REPO_ROOT = APP_DIR.parent
PUBLIC_DIR = APP_DIR / "public"
SAMPLE_CSV_PATH = REPO_ROOT / "sample_data" / "sample_crm_export.csv"
ENV_PATH = REPO_ROOT / ".env"
HISTORY_PATH = APP_DIR / "data" / "history_hashes.json"

DEFAULT_PORT = int(os.environ.get("PORT", "8765"))


def load_env_file(path: Path) -> None:
    if not path.exists():
        return
    for raw_line in path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip().strip('"').strip("'")
        if key and key not in os.environ:
            os.environ[key] = value


load_env_file(ENV_PATH)


def get_ai_config() -> tuple[str, str, str, str]:
    base_url = os.environ.get("AI_API_BASE_URL", "https://api.example.com/v1").rstrip("/")
    api_key = os.environ.get("AI_API_KEY", "").strip()
    validator_id = os.environ.get("VALIDATOR_AGENT_ID", "prospect_validator").strip()
    monitor_id = os.environ.get("MONITOR_AGENT_ID", "hierarchy_monitor").strip()
    return base_url, api_key, validator_id, monitor_id


def load_history() -> dict:
    if not HISTORY_PATH.exists():
        return {}
    try:
        return json.loads(HISTORY_PATH.read_text(encoding="utf-8"))
    except Exception:
        return {}


def save_history(history: dict) -> None:
    HISTORY_PATH.parent.mkdir(parents=True, exist_ok=True)
    HISTORY_PATH.write_text(json.dumps(history, ensure_ascii=False, indent=2), encoding="utf-8")


HONEST_REFUSAL_PATTERNS = [
    r"declined\s*(to\s*share)?\s*(phone|number|whatsapp|wa)",
    r"refused\s*(phone|number|whatsapp)",
    r"no\s*phone\s*honest",
    r"tidak\s*mau\s*(kasih|beri)?\s*(no|nomor|wa|hp)",
    r"menolak\s*(kasih|beri)?\s*(no|nomor|wa|hp)",
    r"privacy",
]

PLACEHOLDER_NUMBERS = {
    "081200000000", "080000000000", "081100000000", "081300000000",
    "085200000000", "08123456789", "081234567890", "08987654321",
    "089876543210", "0000000000", "00000000000", "000000000000",
}

PRODUCT_KEYWORDS = [
    "scooter", "125cc", "155cc", "flagship", "hybrid", "retro", "sport",
    "touring", "commuter", "motorcycle", "bike", "matic", "maxi"
]


def normalize_phone(raw: str) -> str:
    if not raw:
        return ""
    s = raw.strip()
    if s.upper().startswith("HASH_") or "*" in s or "X" in s.upper():
        return s.upper() if s.upper().startswith("HASH_") else s
    digits = re.sub(r"\D", "", s)
    if digits.startswith("628"):
        digits = "0" + digits[2:]
    return digits


def is_masked_or_hash(raw: str) -> bool:
    s = (raw or "").strip()
    return s.upper().startswith("HASH_") or "*" in s or "X" in s.upper()


def mask_phone_pii(raw: str, normalized: str, is_placeholder: bool) -> str:
    s = (raw or "").strip()
    if not s or s == "-":
        return "-"
    if is_placeholder or is_masked_or_hash(s):
        return s
    if len(normalized) >= 8:
        return f"{normalized[:4]}-****-{normalized[-4:]}"
    return "****"


def phone_hash(normalized: str) -> str:
    if not normalized:
        return ""
    if normalized.upper().startswith("HASH_"):
        return normalized.upper()
    digest = hashlib.sha256(normalized.encode("utf-8")).hexdigest()[:8].upper()
    return f"HASH_{digest}"


def is_honest_refusal(phone_raw: str, notes: str) -> bool:
    combined = f"{phone_raw} {notes}".lower()
    return any(re.search(pat, combined) for pat in HONEST_REFUSAL_PATTERNS)


def check_placeholder_reason(raw: str, normalized: str) -> str | None:
    if not normalized:
        return "Missing or unreadable phone number"
    if is_masked_or_hash(raw):
        return None
    if normalized in PLACEHOLDER_NUMBERS:
        return f"Placeholder pattern detected ({raw.strip()})"
    if re.search(r"(\d)\1{4,}", normalized):
        return "Extreme repeated digits (>=5 identical digits in a row)"
    if normalized.endswith("00000") or normalized.endswith("000000"):
        return "Trailing zero placeholder pattern"
    if "123456" in normalized or "987654" in normalized or "234567" in normalized:
        return "Sequential artificial digit pattern"
    if not normalized.startswith("08"):
        return "Invalid mobile prefix (expected 08xx / 628xx)"
    if len(normalized) < 10 or len(normalized) > 13:
        return f"Non-standard phone length ({len(normalized)} digits)"
    return None


def pick_col(row: dict, candidates: list[str], default: str = "") -> str:
    lower_map = {k.strip().lower(): v for k, v in row.items() if k is not None}
    for cand in candidates:
        for k, v in lower_map.items():
            if cand == k or cand in k:
                if v is not None and str(v).strip() != "":
                    return str(v).strip()
    return default


def parse_tabular(text: str) -> list[dict]:
    cleaned = text.strip().lstrip("\ufeff")
    if not cleaned:
        return []
    first_line = cleaned.splitlines()[0]
    delimiter = "\t" if "\t" in first_line else (";" if first_line.count(";") > first_line.count(",") else ",")
    reader = csv.DictReader(io.StringIO(cleaned), delimiter=delimiter)
    return [dict(r) for r in reader if any((v or "").strip() for v in r.values())]


def detect_barrier(crm_status: str, notes: str) -> str:
    c = (notes or "").lower()
    st = (crm_status or "").lower()
    if "not interested" in st:
        return "N/A"
    is_constrained = ("budget" in st) or ("unable" in st) or ("tidak mampu" in st)
    has_cue = any(k in c for k in [
        "only has", "waiting for payday", "low-dp", "too high", "trade in",
        "trade-in", "next month", "harvest", "family discussion", "belum cukup"
    ])
    if not is_constrained and not has_cue:
        return "NO_BARRIER"
    if any(k in c for k in ["dp", "down payment", "trade in", "trade-in"]):
        return "DOWN_PAYMENT_CONSTRAINT"
    if any(k in c for k in ["installment", "monthly", "tenor", "leasing", "cicilan"]):
        return "INSTALLMENT_CONSTRAINT"
    if any(k in c for k in ["payday", "next month", "harvest", "family", "waiting", "later"]):
        return "TIMING_CONSTRAINT"
    if is_constrained:
        return "UNCLEAR_BARRIER"
    return "NO_BARRIER"


def score_buyer(source: str, crm_status: str, notes: str, is_invalid: bool) -> tuple[int, str]:
    if is_invalid:
        return 0, "COLD"
    src = (source or "").lower()
    st = (crm_status or "").lower()
    c = (notes or "").lower()

    if any(k in src for k in ["social", "tiktok", "instagram", "online", "inbound"]):
        src_pts = 40
    elif any(k in src for k in ["walk in", "walk-in", "showroom", "service", "referral"]):
        src_pts = 35
    elif any(k in src for k in ["event", "expo", "partner"]):
        src_pts = 20
    else:
        src_pts = 10

    sig_pts = 0
    if "interested" in st and "budget" not in st and "unable" not in st:
        sig_pts += 15
    elif "interested" in st:
        sig_pts += 10
    if any(m in c for m in PRODUCT_KEYWORDS):
        sig_pts += 15
    if any(k in c for k in ["cash", "credit", "financing", "dp", "down payment", "tenor", "installment", "trade"]):
        sig_pts += 15
    if any(k in c for k in ["this week", "today", "tomorrow", "ready", "survey", "payday"]):
        sig_pts += 10
    if len(c) >= 25:
        sig_pts += 5

    total = min(100, src_pts + min(60, sig_pts))
    tier = "HOT" if total >= 75 else ("WARM" if total >= 45 else "COLD")
    return total, tier


def analyze_csv(csv_text: str, check_history: bool = True) -> dict:
    raw_rows = parse_tabular(csv_text)
    if not raw_rows:
        return {"error": "CSV/table data is empty or missing column headers."}

    history_db = load_history() if check_history else {}
    cross_day_dup_total = 0

    parsed = []
    phone_to_names: dict[str, set[str]] = defaultdict(set)
    phone_counts: Counter = Counter()
    notes_counts: Counter = Counter()
    rep_day_counts: Counter = Counter()

    for idx, row in enumerate(raw_rows, start=1):
        pid = pick_col(row, ["id", "code", "no"], f"L{idx:03d}")
        date_val = pick_col(row, ["date", "tanggal"], "-")
        branch = pick_col(row, ["branch", "dealer", "cabang"], "-")
        rep = pick_col(row, ["salesrep", "sales", "rep"], "Unassigned")
        name = pick_col(row, ["prospectname", "prospect", "customer", "name"], f"Prospect {idx}")
        phone_raw = pick_col(row, ["whatsappnumber", "whatsapp", "phone", "mobile", "nomor"], "")
        source = pick_col(row, ["source", "channel", "sumber"], "Unknown")
        crm_status = pick_col(row, ["crmstatus", "status"], "-")
        fu_raw = pick_col(row, ["followups", "followup", "follow up", "fu"], "1")
        notes = pick_col(row, ["notes", "comment", "komentar", "catatan"], "")

        fu_digits = re.findall(r"\d+", fu_raw)
        follow_ups = int(fu_digits[0]) if fu_digits else 0

        honest = is_honest_refusal(phone_raw, notes)
        norm_phone = "" if honest else normalize_phone(phone_raw)
        placeholder_reason = None if honest else check_placeholder_reason(phone_raw, norm_phone)

        if not honest and norm_phone and not placeholder_reason:
            phone_counts[norm_phone] += 1
            phone_to_names[norm_phone].add(name.lower())

        norm_notes = re.sub(r"\s+", " ", notes.strip().lower())
        if norm_notes:
            notes_counts[norm_notes] += 1

        rep_day_counts[(rep, date_val)] += 1

        parsed.append({
            "id": pid, "date": date_val, "branch": branch, "rep": rep, "name": name,
            "phone_raw": phone_raw, "norm_phone": norm_phone, "honest": honest,
            "placeholder_reason": placeholder_reason, "source": source,
            "crm_status": crm_status, "follow_ups": follow_ups,
            "notes": notes, "norm_notes": norm_notes,
        })

    prospects_out = []
    status_counts = Counter()
    tier_counts = Counter()
    barrier_counts = Counter()
    rep_stats = defaultdict(lambda: {
        "rep": "", "branch": "-", "total": 0, "valid": 0,
        "invalid_placeholder": 0, "invalid_duplicate": 0,
        "supervisor_review": 0, "honest_no_phone": 0,
        "single_fu": 0, "hot_leads": 0, "exact_5_days": 0
    })

    for (r_name, _dt), cnt in rep_day_counts.items():
        if cnt == 5:
            rep_stats[r_name]["exact_5_days"] += 1

    single_fu_total = 0
    empty_notes_total = 0
    identical_notes_total = 0
    constrained_total = 0

    for item in parsed:
        indicators = []
        risk_score = 0

        is_dup = (
            not item["honest"] and item["norm_phone"] and not item["placeholder_reason"]
            and phone_counts[item["norm_phone"]] > 1
        )
        p_hash_cand = phone_hash(item["norm_phone"]) if (item["norm_phone"] and not item["honest"] and not item["placeholder_reason"]) else ""
        prior_entries = history_db.get(p_hash_cand, []) if p_hash_cand else []
        is_cross_day = any(
            pe.get("date") != item["date"] or pe.get("rep") != item["rep"] or pe.get("name_key") != item["name"].strip().lower()
            for pe in prior_entries
        )
        if is_cross_day:
            cross_day_dup_total += 1

        is_empty_notes = not item["norm_notes"]
        is_dup_notes = bool(item["norm_notes"]) and notes_counts[item["norm_notes"]] > 1
        is_single_fu = item["follow_ups"] <= 1
        is_generic_name = item["name"].strip().lower() in {"test", "test user", "aaa", "prospect", "customer"}
        is_exact_5 = rep_day_counts[(item["rep"], item["date"])] == 5

        if is_single_fu:
            single_fu_total += 1
        if is_empty_notes:
            empty_notes_total += 1
        if is_dup_notes:
            identical_notes_total += 1
        if "budget" in item["crm_status"].lower() or "unable" in item["crm_status"].lower():
            constrained_total += 1

        if item["honest"]:
            status = "HONEST_NO_PHONE"
            risk_score = 0
            indicators.append("Ethical opt-out: customer declined phone (not counted as invalid)")
        elif item["placeholder_reason"]:
            status = "INVALID_PLACEHOLDER"
            risk_score = 95
            indicators.append(item["placeholder_reason"])
        elif is_dup or is_cross_day:
            status = "INVALID_DUPLICATE"
            if is_dup:
                distinct_n = len(phone_to_names[item["norm_phone"]])
                risk_score = 90 if distinct_n >= 3 else 80
                indicators.append(f"Repeated phone hash ({phone_counts[item['norm_phone']]}x across {distinct_n} names)")
            if is_cross_day:
                risk_score = max(risk_score, 85)
                prev = prior_entries[0]
                indicators.append(f"Cross-day duplicate: logged {prev.get('date','-')} by {prev.get('rep','-')}")
        else:
            if is_empty_notes:
                risk_score += 25
                indicators.append("Empty notes")
            if is_dup_notes:
                risk_score += 25
                indicators.append(f"Copy-pasted note ({notes_counts[item['norm_notes']]}x)")
            if is_single_fu:
                risk_score += 15
                indicators.append("Single follow-up only")
            if is_generic_name:
                risk_score += 25
                indicators.append("Generic prospect name")
            if is_exact_5 and (is_empty_notes or is_dup_notes or is_single_fu):
                risk_score += 15
                indicators.append("Part of exact-5 daily quota batch")
            risk_score = min(74, risk_score)
            status = "SUPERVISOR_REVIEW" if risk_score >= 40 else "VALID"
            if status == "VALID" and not indicators:
                indicators.append("Clean record with specific interaction context")

        is_invalid = status in ("INVALID_PLACEHOLDER", "INVALID_DUPLICATE")
        buyer_score, buyer_tier = score_buyer(item["source"], item["crm_status"], item["notes"], is_invalid)
        barrier = "N/A" if is_invalid else detect_barrier(item["crm_status"], item["notes"])

        masked_phone = mask_phone_pii(item["phone_raw"], item["norm_phone"], status == "INVALID_PLACEHOLDER")
        p_hash = phone_hash(item["norm_phone"]) if (item["norm_phone"] and not item["honest"] and status != "INVALID_PLACEHOLDER") else "-"

        status_counts[status] += 1
        tier_counts[buyer_tier] += 1
        if barrier not in ("N/A", "NO_BARRIER"):
            barrier_counts[barrier] += 1

        st_rep = rep_stats[item["rep"]]
        st_rep["rep"] = item["rep"]
        if item["branch"] != "-":
            st_rep["branch"] = item["branch"]
        st_rep["total"] += 1
        st_rep[status.lower()] += 1
        if is_single_fu:
            st_rep["single_fu"] += 1
        if buyer_tier == "HOT":
            st_rep["hot_leads"] += 1

        prospects_out.append({
            "id": item["id"], "date": item["date"], "branch": item["branch"],
            "rep": item["rep"], "name": item["name"], "phone_masked": masked_phone,
            "phone_hash": p_hash, "source": item["source"], "crm_status": item["crm_status"],
            "follow_ups": item["follow_ups"], "notes": item["notes"],
            "status": status, "risk_score": risk_score, "buyer_score": buyer_score,
            "buyer_tier": buyer_tier, "buyer_barrier": barrier, "audit_indicators": indicators,
        })

    total = len(prospects_out)
    invalid_total = status_counts["INVALID_PLACEHOLDER"] + status_counts["INVALID_DUPLICATE"]
    invalid_pct = round((invalid_total / total) * 100, 1) if total else 0.0
    single_fu_pct = round((single_fu_total / total) * 100, 1) if total else 0.0

    reps_out = []
    for r in rep_stats.values():
        r_inv = r["invalid_placeholder"] + r["invalid_duplicate"]
        r["invalid_pct"] = round((r_inv / r["total"]) * 100, 1) if r["total"] else 0.0
        flags = []
        if r["invalid_pct"] > 10:
            flags.append("CRITICAL >10%")
        elif r["invalid_pct"] > 5:
            flags.append("WARNING >5%")
        if r["exact_5_days"] > 0:
            flags.append("EXACT-5 QUOTA")
        r["flags"] = flags
        reps_out.append(r)
    reps_out.sort(key=lambda x: (-x["invalid_pct"], -x["total"]))

    return {
        "summary": {
            "total": total,
            "valid": status_counts["VALID"],
            "supervisor_review": status_counts["SUPERVISOR_REVIEW"],
            "invalid_placeholder": status_counts["INVALID_PLACEHOLDER"],
            "invalid_duplicate": status_counts["INVALID_DUPLICATE"],
            "cross_day_duplicate": cross_day_dup_total,
            "history_hashes_count": len(history_db),
            "honest_no_phone": status_counts["HONEST_NO_PHONE"],
            "invalid_total": invalid_total,
            "invalid_pct": invalid_pct,
            "single_fu_pct": single_fu_pct,
            "empty_notes_total": empty_notes_total,
            "identical_notes_total": identical_notes_total,
            "constrained_total": constrained_total,
            "hot_total": tier_counts["HOT"],
            "warm_total": tier_counts["WARM"],
            "cold_total": tier_counts["COLD"],
            "barriers": dict(barrier_counts),
        },
        "prospects": prospects_out,
        "rep_summary": reps_out,
        "supervisor_samples": sorted([p for p in prospects_out if p["risk_score"] >= 40], key=lambda x: -x["risk_score"])[:10],
    }


def call_ai_agent(agent_nickname: str, query: str) -> dict:
    base_url, api_key, _, _ = get_ai_config()
    if not api_key or api_key == "your_project_api_key_here":
        raise ValueError("AI_API_KEY is not configured in .env (Layer 01 works offline without it).")
    req = urllib.request.Request(
        url=f"{base_url}/chat/completions",
        data=json.dumps({"agent_nickname": agent_nickname, "query": query}).encode("utf-8"),
        headers={"Content-Type": "application/json", "X-API-KEY": api_key},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=120) as resp:
        return json.loads(resp.read().decode("utf-8"))


class ValidatorHandler(BaseHTTPRequestHandler):
    def send_json(self, data: dict, status: int = 200) -> None:
        raw = json.dumps(data, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def send_file(self, path: Path, content_type: str) -> None:
        if not path.exists():
            self.send_json({"error": "File not found"}, status=404)
            return
        raw = path.read_bytes()
        self.send_response(200)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def read_json(self) -> dict:
        length = int(self.headers.get("Content-Length", "0"))
        return json.loads(self.rfile.read(length).decode("utf-8")) if length > 0 else {}

    def do_GET(self) -> None:
        path = urlparse(self.path).path
        if path in ("/", "/index.html"):
            self.send_file(PUBLIC_DIR / "index.html", "text/html; charset=utf-8")
        elif path == "/style.css":
            self.send_file(PUBLIC_DIR / "style.css", "text/css; charset=utf-8")
        elif path == "/app.js":
            self.send_file(PUBLIC_DIR / "app.js", "application/javascript; charset=utf-8")
        elif path == "/api/health":
            _, api_key, v_id, m_id = get_ai_config()
            self.send_json({
                "ok": True,
                "ai_configured": bool(api_key and api_key != "your_project_api_key_here"),
                "agents": [v_id, m_id],
                "history_hashes_count": len(load_history()),
            })
        elif path == "/api/sample":
            self.send_json({"csv": SAMPLE_CSV_PATH.read_text(encoding="utf-8")})
        else:
            self.send_json({"error": "Not found"}, status=404)

    def do_POST(self) -> None:
        path = urlparse(self.path).path
        body = self.read_json()

        if path == "/api/analyze":
            res = analyze_csv(body.get("csv", ""), check_history=bool(body.get("check_history", True)))
            self.send_json(res, status=400 if "error" in res else 200)
        elif path == "/api/history/commit":
            res = analyze_csv(body.get("csv", ""), check_history=False)
            if "error" in res:
                self.send_json(res, status=400)
                return
            hist = load_history()
            added = 0
            for p in res["prospects"]:
                h = p["phone_hash"]
                if not h or h == "-" or p["status"] in ("INVALID_PLACEHOLDER", "HONEST_NO_PHONE"):
                    continue
                entry = {"date": p["date"], "rep": p["rep"], "branch": p["branch"], "name_key": p["name"].strip().lower()}
                bucket = hist.setdefault(h, [])
                if entry not in bucket:
                    bucket.append(entry)
                    added += 1
            save_history(hist)
            self.send_json({"ok": True, "added_entries": added, "history_hashes_count": len(hist)})
        elif path == "/api/history/clear":
            save_history({})
            self.send_json({"ok": True, "history_hashes_count": 0})
        elif path == "/api/audit-ai":
            _, _, v_id, _ = get_ai_config()
            res = analyze_csv(body.get("csv", ""))
            if "error" in res:
                self.send_json(res, status=400)
                return
            rows = res["prospects"][: int(body.get("max_rows", 15))]
            prompt = "Audit masked CRM batch:\n" + "\n".join(
                f"{i}. {r['id']} | {r['rep']} | {r['phone_masked']} | {r['source']} | {r['crm_status']} | FU:{r['follow_ups']} | {r['notes']}"
                for i, r in enumerate(rows, 1)
            )
            try:
                reply = call_ai_agent(v_id, prompt)
                self.send_json({"agent": v_id, "content": reply.get("content", "")})
            except Exception as e:
                self.send_json({"error": str(e)}, status=502)
        else:
            self.send_json({"error": "Not found"}, status=404)


def run_server() -> None:
    server = ThreadingHTTPServer(("127.0.0.1", DEFAULT_PORT), ValidatorHandler)
    print(f"3-Layer Sales Prospect Validator running at http://127.0.0.1:{DEFAULT_PORT}")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


if __name__ == "__main__":
    run_server()
