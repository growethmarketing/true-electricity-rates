"""Read each plan's Electricity Facts Label (EFL) once, pull out its exact charges with Claude,
and keep those charges only if they reproduce the prices Power to Choose lists at 500/1,000/2,000 kWh.

Usage: python3 scripts/efl_pipeline.py public/plans.json efl
Needs ANTHROPIC_API_KEY for new fact sheets; cached ones are reused without it.
"""
import datetime, hashlib, json, os, re, subprocess, sys, urllib.parse, urllib.request
from concurrent.futures import ThreadPoolExecutor

PLANS, OUT = sys.argv[1], sys.argv[2]
CACHE = os.path.join(OUT, "cache"); os.makedirs(CACHE, exist_ok=True)
KEY = os.environ.get("ANTHROPIC_API_KEY", "")
MODEL = os.environ.get("EFL_MODEL", "claude-haiku-5-5")
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36"
TOL = 0.08  # cents per kWh; EFL average prices are rounded to 0.1 cent

def efl_url(url):
    """Vistra brands (Express, Veteran, TriEagle...) show EFLs in a script viewer; ask its PDF API directly."""
    u = urllib.parse.urlparse(url)
    if u.path.rstrip("/").endswith("/PDFGenerator"):
        q = dict(urllib.parse.parse_qsl(u.query))
        if q.get("formType") == "EnergyFactsLabel" and q.get("comProdId"):
            today = datetime.date.today().isoformat()
            return (f"{u.scheme}://{u.netloc}/api/getdocument?docType=EnergyFactsLabel&productid={q['comProdId']}"
                    f"&efldate={today}T00:00:00&tdsp={q.get('tdsp','ONCOR')}&language={q.get('lang','en')}"
                    f"&classification={q.get('custClass','Residential')}")
    return urllib.parse.quote(url, safe=":/?&=%#+,;@!$'()*~")

def fetch_text(url):
    last = None
    for timeout in (40, 90):
        try:
            req = urllib.request.Request(efl_url(url), headers={"User-Agent": UA, "Accept": "application/pdf,text/html,*/*"})
            with urllib.request.urlopen(req, timeout=timeout) as r: body = r.read()
            if body[:5] == b"%PDF-":
                fn = f"/tmp/efl_{hashlib.md5(url.encode()).hexdigest()}.pdf"; open(fn, "wb").write(body)
                return subprocess.run(["pdftotext", "-layout", fn, "-"], capture_output=True, text=True).stdout
            txt = re.sub(r"<[^>]+>", " ", body.decode("utf-8", "ignore"))
            return re.sub(r"[ \t]+", " ", txt)
        except Exception as e:
            last = f"{type(e).__name__}: {e}"
            if "403" in last: break
    raise RuntimeError(last)

PROMPT = """Read this Texas Electricity Facts Label (EFL) and reply with ONE JSON object and nothing else (no comments, no prose).
Keys:
- energy_tiers: list of {"from_kwh": number, "to_kwh": number or null, "cents": number}. Provider energy charge in cents per kWh, one row per tier; to_kwh null means no upper limit. If a charge applies only above N kWh, add a 0-cent row from 0 to N.
- base_monthly: provider base or monthly charge in dollars per month (0 if none).
- tdu_cents_per_kwh: TDU/Oncor delivery charge in cents per kWh as stated on the label (0 if not stated or bundled).
- tdu_monthly: TDU/Oncor delivery charge in dollars per month as stated (0 if not stated or bundled).
- credits: list of {"min_kwh": number, "max_kwh": number or null, "amount": number} usage bill credits in dollars; rows add on top of each other.
- min_usage_fee: {"below_kwh": number, "amount": number} or null.
- time_of_use: true or false (true if price depends on time of day or week, e.g. free nights).
- catch: one plain-English sentence on what a shopper should watch for, or "".
Convert dollars per kWh to cents (0.0872 dollars = 8.72 cents). Use the numbers the label's own average price table is based on."""

def extract(text):
    body = json.dumps({"model": MODEL, "max_tokens": 900, "messages": [{"role": "user", "content": PROMPT + "\n\nEFL TEXT:\n" + text[:14000]}]}).encode()
    req = urllib.request.Request("https://api.anthropic.com/v1/messages", data=body, headers={
        "x-api-key": KEY, "anthropic-version": "2023-06-01", "content-type": "application/json"})
    with urllib.request.urlopen(req, timeout=120) as r: resp = json.load(r)
    out = "".join(c.get("text", "") for c in resp.get("content", []))
    out = re.sub(r"//[^\n\"]*\n", "\n", out)
    if "{" not in out: raise ValueError("no JSON in reply: " + out[:120])
    return json.loads(out[out.index("{"): out.rindex("}") + 1])

def n(x): return float(x) if isinstance(x, (int, float)) else 0.0

def clean(e):
    """Claude sometimes writes null instead of 0; normalize so the math never sees None."""
    tiers = [dict(from_kwh=n(t.get("from_kwh")), to_kwh=(n(t["to_kwh"]) if t.get("to_kwh") is not None else None), cents=n(t.get("cents")))
             for t in (e.get("energy_tiers") or []) if isinstance(t, dict)]
    creds = [dict(min_kwh=n(c.get("min_kwh")), max_kwh=(n(c["max_kwh"]) if c.get("max_kwh") is not None else None), amount=n(c.get("amount")))
             for c in (e.get("credits") or []) if isinstance(c, dict) and n(c.get("amount"))]
    fee = e.get("min_usage_fee") if isinstance(e.get("min_usage_fee"), dict) else None
    fee = dict(below_kwh=n(fee.get("below_kwh")), amount=n(fee.get("amount"))) if fee and n(fee.get("amount")) else None
    return dict(energy_tiers=tiers or [dict(from_kwh=0.0, to_kwh=None, cents=0.0)], base_monthly=n(e.get("base_monthly")),
                tdu_cents_per_kwh=n(e.get("tdu_cents_per_kwh")), tdu_monthly=n(e.get("tdu_monthly")), credits=creds,
                min_usage_fee=fee, time_of_use=bool(e.get("time_of_use")), catch=str(e.get("catch") or ""))

def bill(e, k):
    energy = sum(max(0, min(k, t["to_kwh"] if t["to_kwh"] is not None else k) - t["from_kwh"]) * t["cents"] for t in e["energy_tiers"]) / 100
    fee = e["min_usage_fee"]["amount"] if e["min_usage_fee"] and k < e["min_usage_fee"]["below_kwh"] else 0
    cred = sum(c["amount"] for c in e["credits"] if k >= c["min_kwh"] and (c["max_kwh"] is None or k <= c["max_kwh"]))
    return e["base_monthly"] + e["tdu_monthly"] + energy + e["tdu_cents_per_kwh"] * k / 100 + fee - cred

# Delivery charges per utility, learned each run from the fact sheets that list them (most common pair wins).
DELIVERY = {"oncor": (6.8673, 4.06)}

def check(e, p):
    got = [round(bill(e, k) / k * 100, 3) for k in (500, 1000, 2000)]
    return all(abs(g - want) <= TOL for g, want in zip(got, p["p"])), got

def verify(e, p, delivery=None):
    """Try the label as read; then with Oncor delivery added when the label only says 'passed through';
    then with a constant monthly amount (autopay credit, missed base charge) that explains all three prices."""
    tries = [("", e)]
    if not e["tdu_cents_per_kwh"] and not e["tdu_monthly"] and delivery:
        tries.append(("utility delivery added", dict(e, tdu_cents_per_kwh=delivery[0], tdu_monthly=delivery[1])))
    for note, x in list(tries):
        d = [(want - g) * k / 100 for g, want, k in zip(check(x, p)[1], p["p"], (500, 1000, 2000))]
        if max(d) - min(d) <= 1.2 and abs(sum(d) / 3) <= 25:
            tries.append(((note + "; " if note else "") + f"monthly adjustment {sum(d)/3:+.2f}", dict(x, base_monthly=round(x["base_monthly"] + sum(d) / 3, 2))))
    for note, x in tries:
        ok, got = check(x, p)
        if ok: return True, x, note, got
    return False, e, "", check(e, p)[1]

def work(p):
    url = p.get("efl") or ""
    cf = os.path.join(CACHE, f"{p['id']}.json")
    c = json.load(open(cf)) if os.path.exists(cf) else {}
    if c.get("url") != url:
        # Keep the old fact sheet: customers signed up under it may still be on it (the bill explainer matches against these).
        if c.get("text"):
            af = os.path.join(OUT, "archive", f"{p['id']}-{hashlib.md5((c.get('url') or '').encode()).hexdigest()[:8]}.json")
            os.makedirs(os.path.dirname(af), exist_ok=True)
            json.dump(dict(c, id=str(p["id"]), archived=datetime.date.today().isoformat()), open(af, "w"), indent=1)
        c = {"url": url}
    if "text" not in c and url:
        try: c["text"] = fetch_text(url)[:20000]
        except Exception as ex: c["fetch_error"] = str(ex)[:200]
    if c.get("text") and "fields" not in c and KEY:
        try: c["fields"] = extract(c["text"])
        except Exception as ex: c["extract_error"] = str(ex)[:200]
    json.dump(c, open(cf, "w"), indent=1)
    return p, c

plans = json.load(open(PLANS))
with ThreadPoolExecutor(6) as ex: results = list(ex.map(work, plans))
from collections import Counter
seen_d = {}
for p, c in results:
    try:
        f = clean(c["fields"])
        if f["tdu_cents_per_kwh"] > 1 and f["tdu_monthly"] > 0:
            seen_d.setdefault(p.get("tdu", "oncor"), Counter())[(round(f["tdu_cents_per_kwh"], 4), round(f["tdu_monthly"], 2))] += 1
    except Exception: pass
for t, cnt in seen_d.items(): DELIVERY[t] = cnt.most_common(1)[0][0]
keep, stats, rows = [], {}, []
for p, c in results:
    status = "no fact sheet" if c.get("fetch_error") or not c.get("text") else "not read yet" if "fields" not in c else ""
    if not status:
        try: e = clean(c["fields"])
        except Exception: e = None
        if e is None: status = "unreadable"
        elif e["time_of_use"]: status = "time of use"
        else:
            ok, e, note, got = verify(e, p, DELIVERY.get(p.get("tdu", "oncor")))
            if note: p["efl_note"] = note
            if ok:
                status = "verified"
                p.update(m="efl", e={k: e[k] for k in ("energy_tiers", "base_monthly", "tdu_cents_per_kwh", "tdu_monthly", "credits", "min_usage_fee")})
                if e.get("catch"): p["catch"] = e["catch"][:200]
                cr = [c for c in (e.get("credits") or []) if c.get("amount")]
                if cr: p["cr"] = [[c["min_kwh"], c["amount"]] for c in cr]
                else: p.pop("cr", None)
            else:
                status = "mismatch"; p["efl_got"] = got
    p["efl_status"] = status
    # Agreed rule: drop a plan only if we could not verify it from its fact sheet AND its prices look tricky
    # (bill credit plans our 3-price model could not explain, or prices that jump around between usage levels).
    tricky = (p["m"] == "pts") and (abs(p["p"][0] - p["p"][1]) > 3 or abs(p["p"][1] - p["p"][2]) > 3)
    stats[status] = stats.get(status, 0) + 1
    rows.append(f"| {p.get('tdu','oncor')} | {p['rep']} | {p['n']} | {status}{' · dropped (tricky, unverified)' if tricky and status != 'verified' else ''} |")
    if status == "verified" or not tricky: keep.append(p)
json.dump(keep, open(PLANS, "w"), separators=(",", ":"))
rep = [f"# Fact sheet check", f"{datetime.datetime.utcnow():%Y-%m-%d %H:%M} UTC · {len(plans)} plans in, {len(keep)} shown", ""]
rep += [f"- {k}: {v}" for k, v in sorted(stats.items(), key=lambda x: -x[1])] + ["", "Delivery charges used: " + ", ".join(f"{k} {v[0]}¢ + ${v[1]}" for k, v in sorted(DELIVERY.items())), "", "| Utility | Provider | Plan | Fact sheet |", "|---|---|---|---|"] + sorted(rows)
open(os.path.join(OUT, "REPORT.md"), "w").write("\n".join(rep) + "\n"); print("\n".join(rep[:10]))
