"""Build the fact-sheet index the bill explainer matches bills against.

Keeps every fact sheet we have ever read, including plans that have since left Power to Choose:
- efl/meta.json     plan id -> provider, plan name, utility, term, first/last day seen (grows forever)
- efl/cache/*.json  the current fact sheet of each plan id (written by efl_pipeline.py)
- efl/archive/*.json older fact sheets, saved when a plan's fact sheet link changed
Writes public/efl-index.json (no personal data; only plan prices).

Usage: python3 scripts/build_bill_index.py public/plans.json efl public/efl-index.json
"""
import datetime, glob, json, os, re, sys
from collections import Counter

PLANS, EFL, OUT = sys.argv[1], sys.argv[2], sys.argv[3]
today = datetime.date.today().isoformat()
plans = {str(p["id"]): p for p in json.load(open(PLANS))}
mf = os.path.join(EFL, "meta.json")
meta = json.load(open(mf)) if os.path.exists(mf) else {}
for i, p in plans.items():
    m = meta.setdefault(i, {"first_seen": today})
    m.update(rep=p["rep"], n=p["n"], tdu=p.get("tdu", "oncor"), t=p.get("t"), rt=p.get("rt"), p=p.get("p"), efl=p.get("efl"), last_seen=today)
json.dump(meta, open(mf, "w"), indent=0, sort_keys=True)

def n(x): return float(x) if isinstance(x, (int, float)) else 0.0
def clean(e):
    tiers = [dict(from_kwh=n(t.get("from_kwh")), to_kwh=(n(t["to_kwh"]) if t.get("to_kwh") is not None else None), cents=n(t.get("cents")))
             for t in (e.get("energy_tiers") or []) if isinstance(t, dict)]
    creds = [dict(min_kwh=n(c.get("min_kwh")), max_kwh=(n(c["max_kwh"]) if c.get("max_kwh") is not None else None), amount=n(c.get("amount")))
             for c in (e.get("credits") or []) if isinstance(c, dict) and n(c.get("amount"))]
    fee = e.get("min_usage_fee") if isinstance(e.get("min_usage_fee"), dict) else None
    fee = dict(below_kwh=n(fee.get("below_kwh")), amount=n(fee.get("amount"))) if fee and n(fee.get("amount")) else None
    return dict(energy_tiers=tiers or [dict(from_kwh=0.0, to_kwh=None, cents=0.0)], base_monthly=n(e.get("base_monthly")),
                tdu_cents_per_kwh=n(e.get("tdu_cents_per_kwh")), tdu_monthly=n(e.get("tdu_monthly")), credits=creds, min_usage_fee=fee)

# Version / product codes. Texas fact sheets must carry a version number; providers print it in many styles:
# "Version #LetsGo3-TNMPH-20261223", "Ver. #: GridPlus 12_AEPN_...", or a bare code on the last lines (R1F00203602827A).
LABELED = re.compile(r"(?:EFL\s*)?(?:Version|Ver\.)\s*(?:#|No\.?|Number|Code|ID)?\s*[:#]?\s*:?\s*([^\n|]{3,80})", re.I)
TOKEN = re.compile(r"[A-Za-z0-9][A-Za-z0-9_\-.]{6,60}[A-Za-z0-9]")
def norm(s): return re.sub(r"[^A-Z0-9]", "", s.upper())
JUNK = re.compile(r"^(\d{1,2}(AM|PM)-|1?-?8(00|33|44|55|66|77|88)-|\d{3}-\d{3}-\d{4}|\d{1,2}-[A-Za-z]{3}-\d{4}$)|www|http|@|\.com", re.I)
def codes(text):
    out = []
    for m in LABELED.finditer(text or ""):
        v = m.group(1).strip()
        if re.search(r'["{}]', v): v = max(TOKEN.findall(v) or [""], key=len)
        if re.search(r"\d", v) and not re.search(r"certificate|p\.?o\.? box|license|©", v, re.I) and not JUNK.search(v): out.append(v)
    tail = [l.strip() for l in (text or "").split("\n") if l.strip()][-8:]
    for l in tail:
        for t in TOKEN.findall(l):
            if re.search(r"\d", t) and re.search(r"[A-Za-z]", t) and "." not in t.strip(".") and not JUNK.search(t):
                out.append(t)
    seen, res = set(), []
    for c in out:
        k = norm(c)
        if len(k) >= 6 and k not in seen: seen.add(k); res.append(c[:80])
    return res[:6]

def efl_date(text):
    m = re.search(r"(?:Date|Effective|as of)[^\n]{0,20}?(\d{1,2})/(\d{1,2})/(20\d\d)", text or "", re.I) or \
        re.search(r"(January|February|March|April|May|June|July|August|September|October|November|December) (\d{1,2}), (20\d\d)", text or "")
    if not m: return None
    try:
        if m.group(1).isdigit(): return datetime.date(int(m.group(3)), int(m.group(1)), int(m.group(2))).isoformat()
        return datetime.datetime.strptime(m.group(0)[-25:].strip(), "%B %d, %Y").date().isoformat()
    except Exception: return None

rows, deliv = [], {}
files = [(f, False) for f in glob.glob(os.path.join(EFL, "cache", "*.json"))] + [(f, True) for f in glob.glob(os.path.join(EFL, "archive", "*.json"))]
for f, old in files:
    c = json.load(open(f))
    i = str(c.get("id") or os.path.basename(f)[:-5].split("-")[0])
    m, live = meta.get(i), plans.get(i)
    if not m or not c.get("text"): continue
    e, verified = None, False
    if live and not old and live.get("m") == "efl":
        e, verified = live["e"], True
    elif c.get("fields"):
        try: e = clean(c["fields"])
        except Exception: e = None
    if not e and live and not old and live.get("m") == "credit":
        e = dict(energy_tiers=[dict(from_kwh=0, to_kwh=None, cents=live["r"] * 100)], base_monthly=live["b"], tdu_cents_per_kwh=0, tdu_monthly=0,
                 credits=[dict(min_kwh=a, max_kwh=None, amount=b) for a, b in live.get("cr") or []], min_usage_fee=None)
    if not e: continue
    if verified and e["tdu_cents_per_kwh"] > 1 and e["tdu_monthly"] > 0:
        deliv.setdefault(m["tdu"], Counter())[(e["tdu_cents_per_kwh"], e["tdu_monthly"])] += 1
    rows.append(dict(id=i, rep=m["rep"], n=m["n"], tdu=m["tdu"], t=m.get("t"), rt=m.get("rt"), adv=(m.get("p") or [None, None])[1],
                     live=bool(live) and not old, v=verified, fs=m.get("first_seen"), ls=(today if live and not old else c.get("archived") or m.get("last_seen")),
                     d=efl_date(c["text"]), codes=codes(c["text"]), efl=c.get("url"), e=e))
# Fact sheets that only say "delivery charges passed through": fill in the utility's usual delivery charges so totals are complete.
dd = {t: cnt.most_common(1)[0][0] for t, cnt in deliv.items()}
for r in rows:
    if not r["e"]["tdu_cents_per_kwh"] and not r["e"]["tdu_monthly"] and r["tdu"] in dd:
        r["e"] = dict(r["e"], tdu_cents_per_kwh=dd[r["tdu"]][0], tdu_monthly=dd[r["tdu"]][1]); r["dfill"] = 1
rows.sort(key=lambda r: (r["rep"], r["n"], r["tdu"], not r["live"]))
json.dump({"updated": today, "delivery": {t: list(v) for t, v in dd.items()}, "plans": rows}, open(OUT, "w"), separators=(",", ":"))
print(f"efl-index: {len(rows)} fact sheets ({sum(r['live'] for r in rows)} live, {sum(not r['live'] for r in rows)} archived), "
      f"{sum(bool(r['codes']) for r in rows)} with a version code")
