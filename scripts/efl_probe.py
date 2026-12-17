"""Try to download every plan's Electricity Facts Label, save its text, and report what opened."""
import json, os, re, subprocess, sys, time, urllib.request, urllib.parse
from concurrent.futures import ThreadPoolExecutor
plans = json.load(open(sys.argv[1])); out = sys.argv[2]
os.makedirs(f"{out}/text", exist_ok=True)
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36"
def grab(p):
    url = p.get("efl") or ""
    r = dict(id=p["id"], rep=p["rep"], plan=p["n"], kind=p["m"], url=url)
    if not url: r["result"] = "no link"; return r
    url = urllib.parse.quote(url, safe=":/?&=%#+,;@!$'()*~")  # some providers put spaces in file names
    for attempt in (1, 2):
      try:
        return fetch(p, url, r, 40 if attempt == 1 else 90)
      except Exception as e:
        r["result"] = "blocked or failed"; r["error"] = f"{type(e).__name__}: {e}"[:200]
        if "403" in str(e): break
    return r
def fetch(p, url, r, timeout):
    if True:
        req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "application/pdf,text/html,*/*"})
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            body = resp.read(); r["status"] = resp.status; r["type"] = resp.headers.get("Content-Type", "")
        r["bytes"] = len(body)
        if body[:5] == b"%PDF-":
            fn = f"/tmp/{p['id']}.pdf"; open(fn, "wb").write(body)
            txt = subprocess.run(["pdftotext", "-layout", fn, "-"], capture_output=True, text=True).stdout
            r["result"] = "pdf" if len(txt.strip()) > 200 else "pdf (no text, likely scanned)"
        else:
            txt = re.sub(r"<[^>]+>", " ", body.decode("utf-8", "ignore")); txt = re.sub(r"[ \t]+", " ", txt)
            r["result"] = "html with EFL text" if re.search(r"energy charge|kwh", txt, re.I) else "html, no EFL text"
        open(f"{out}/text/{p['id']}.txt", "w").write(txt)
        m = re.search(r"Energy Charge[^\n]{0,80}?(\d+\.\d+)\s*¢", txt, re.I); r["energy_cents"] = float(m.group(1)) if m else None
        m = re.search(r"Base Charge[^\n]{0,60}?\$\s?(\d+\.\d+)", txt, re.I); r["base_charge"] = float(m.group(1)) if m else None
        r["mentions_tiers"] = bool(re.search(r"\b(tier|first \d[\d,]* kwh|over \d[\d,]* kwh|above \d[\d,]* kwh|greater than \d[\d,]* kwh)", txt, re.I))
        r["mentions_credit"] = bool(re.search(r"credit", txt, re.I))
        r["mentions_time_of_use"] = bool(re.search(r"free nights|free weekends|on-peak|off-peak|time of use", txt, re.I))
        r.pop("error", None)
    return r
with ThreadPoolExecutor(6) as ex: rows = list(ex.map(grab, plans))
json.dump(rows, open(f"{out}/probe.json", "w"), indent=1)
from collections import Counter
c = Counter(r["result"] for r in rows)
lines = [f"# Fact sheet (EFL) access test", f"Run: {time.strftime('%Y-%m-%d %H:%M UTC', time.gmtime())} · {len(rows)} Oncor plans", "", "## Result"]
lines += [f"- {k}: {v}" for k, v in c.most_common()]
lines += ["", "## By provider (opened / total)"]
by = {}
for r in rows: by.setdefault(r["rep"], [0, 0]); by[r["rep"]][1] += 1; by[r["rep"]][0] += r["result"] in ("pdf", "html with EFL text")
lines += [f"- {k}: {a}/{b}" for k, (a, b) in sorted(by.items())]
lines += ["", "## Failures"] + [f"- {r['rep']} | {r['plan']} | {r.get('error', r['result'])}" for r in rows if r["result"] not in ("pdf", "html with EFL text")]
open(f"{out}/REPORT.md", "w").write("\n".join(lines) + "\n"); print("\n".join(lines[:12]))
