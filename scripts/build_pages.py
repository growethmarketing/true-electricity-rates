"""Build one SEO page per utility area from public/plans.json (run after each refresh)."""
import datetime, html, json, os, sys
from collections import Counter
PLANS = json.load(open(sys.argv[1])); OUT = sys.argv[2]
SITE = "https://trueelectricityrates.com"
SHAPE = [.95,.85,.75,.72,.9,1.2,1.45,1.5,1.25,.88,.75,.9]
U = {
 "oncor": dict(slug="oncor-electricity-rates", name="Oncor", area="Dallas–Fort Worth, Central and West Texas", zip="75201",
   cities="Dallas, Fort Worth, Arlington, Plano, Irving, Frisco, Waco, Tyler, Killeen, Midland and Odessa"),
 "cnp": dict(slug="centerpoint-electricity-rates", name="CenterPoint", area="the Houston area", zip="77002",
   cities="Houston, Pasadena, Pearland, Sugar Land, Katy, Baytown, The Woodlands and Galveston"),
 "aepc": dict(slug="aep-texas-central-electricity-rates", name="AEP Texas Central", area="South Texas and the Coastal Bend", zip="78401",
   cities="Corpus Christi, Laredo, McAllen, Harlingen and Victoria"),
 "aepn": dict(slug="aep-texas-north-electricity-rates", name="AEP Texas North", area="West Central Texas", zip="79601",
   cities="Abilene, San Angelo and Vernon"),
 "tnmp": dict(slug="tnmp-electricity-rates", name="TNMP", area="parts of the Gulf Coast, North Central and West Texas", zip="77573",
   cities="League City, Texas City, Dickinson, Alvin, Pecos and Fort Stockton"),
 "lpl": dict(slug="lubbock-electricity-rates", name="Lubbock Power & Light", area="Lubbock", zip="79401", cities="Lubbock"),
}
ART = {"Apartment or small home": "an apartment or small home", "Average Texas home": "an average Texas home", "Large home": "a large home"}
HOMES = [("Apartment or small home", 450, 900), ("Average Texas home", 850, 1800), ("Large home", 1300, 2900)]
e = html.escape

def credit(p, k):
    if p.get("m") == "efl":
        return sum(c["amount"] for c in p["e"].get("credits") or [] if k >= c["min_kwh"] and (c.get("max_kwh") is None or k <= c["max_kwh"]))
    return max([a for m, a in p.get("cr") or [] if k >= m] or [0])
def bill(p, k):
    if p.get("m") == "credit": return p["b"] + p["r"] * k - credit(p, k)
    if p.get("m") == "efl":
        x = p["e"]; en = sum(max(0, min(k, t["to_kwh"] if t["to_kwh"] is not None else k) - t["from_kwh"]) * t["cents"] for t in x["energy_tiers"]) / 100
        fee = x["min_usage_fee"]["amount"] if x.get("min_usage_fee") and k < x["min_usage_fee"]["below_kwh"] else 0
        return x["base_monthly"] + x["tdu_monthly"] + en + x["tdu_cents_per_kwh"] * k / 100 + fee - credit(p, k)
    a, b, c = [v / 100 * k for v, k in zip(p["p"], (500, 1000, 2000))]
    return max(0, a + (k - 500) * (b - a) / 500 if k <= 1000 else b + (k - 1000) * (c - b) / 1000)
def months(lo, hi):
    a, b = SHAPE[3], SHAPE[7]
    return [lo + (hi - lo) * (x - a) / (b - a) for x in SHAPE]
def yearly(p, use): return sum(bill(p, k) for k in use)
def usd(x): return f"${round(x):,}"

now = datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=-6)))
stamp = now.strftime("%B %-d, %Y")
urls = [SITE + "/"]
allu = list(U.items())
for code, u in U.items():
    plans = [p for p in PLANS if p.get("tdu", "oncor") == code]
    fixed12 = [p for p in plans if p["rt"] == "Fixed" and p["t"] >= 12]
    if not fixed12: continue
    d = Counter((round(p["e"]["tdu_cents_per_kwh"], 2), round(p["e"]["tdu_monthly"], 2)) for p in plans
                if p.get("m") == "efl" and p["e"]["tdu_cents_per_kwh"] > 1 and p["e"]["tdu_monthly"] > 0)
    dl = d.most_common(1)[0][0] if d else None
    cards = []
    for label, lo, hi in HOMES:
        use = months(lo, hi); tot = sum(use)
        ranked = sorted(fixed12, key=lambda p: yearly(p, use))[:5]
        li = "".join(f'<li><b>{e(p["n"])}</b><small>{e(p["rep"])} · {p["t"]} months · {yearly(p, use) / tot * 100:.1f}¢ real rate</small>'
                     f'<span class="m">{usd(yearly(p, use) / 12)}<span>per month</span></span></li>' for p in ranked)
        cards.append(f'<div class="home"><h3>{label}</h3><p class="use">{lo:,}–{hi:,} kWh a month · about {round(tot, -2):,.0f} kWh a year</p><ol>{li}</ol></div>')
    adv = min(fixed12, key=lambda p: p["p"][1]); pick = None
    for label, lo, hi in HOMES:
        use_ = months(lo, hi); r_ = sorted(fixed12, key=lambda p: yearly(p, use_))
        if pick is None or r_.index(adv) > pick[0]: pick = (r_.index(adv), label, lo, hi, use_, r_)
    ai, hlabel, hlo, hhi, use, r = pick; ai += 1; best = r[0]
    mild = lambda p: bill(p, hlo) / hlo * 100
    trap = (f'<div class="trap"><div class="bad"><p class="note">Lowest advertised rate</p><h3>{e(adv["n"])}</h3><p>{e(adv["rep"])} · advertised {adv["p"][1]:.1f}¢</p>'
            f'<p class="big">{mild(adv):.1f}¢</p><p>real rate in a {hlo:,} kWh mild month · ranks <b>#{ai}</b> of {len(r)} for this home</p></div>'
            f'<div class="good"><p class="note">Best for this home</p><h3>{e(best["n"])}</h3><p>{e(best["rep"])} · advertised {best["p"][1]:.1f}¢</p>'
            f'<p class="big">{usd(yearly(best, use) / 12)}/mo</p><p>{usd(yearly(adv, use) - yearly(best, use))} a year less than the lowest advertised plan</p></div></div>') if ai > 1 else ""
    dtext = f'{u["name"]} charges about {dl[0]:.2f}¢ per kWh plus ${dl[1]:.2f} a month for delivery. Every provider passes that same charge through, so only the energy part of the price differs.' if dl else \
            f'{u["name"]} charges the same delivery fee no matter which provider you pick; only the energy part of the price differs.'
    faq = [(f"Who is {u['name']}?", f"{u['name']} owns the poles and wires in {u['area']}. It delivers your power and fixes outages, but it doesn't sell electricity. You buy that from a retail provider you choose."),
           (f"Can I choose my electricity provider in {u['name']}'s area?", f"Yes. Homes served by {u['name']} can pick from {len(plans)} residential plans listed on Power to Choose today. Switching doesn't change who delivers your power."),
           (f"What are {u['name']}'s delivery charges?", dtext),
           ("Why is the advertised rate different from what I pay?", "Advertised rates assume you use exactly 1,000 kWh every month. Bill credits, base charges and tiers make your real price higher or lower depending on how much you actually use each month.")]
    fq = "".join(f"<details><summary>{e(q)}</summary><p>{e(a)}</p></details>" for q, a in faq)
    ld = json.dumps({"@context": "https://schema.org", "@type": "FAQPage", "mainEntity": [
        {"@type": "Question", "name": q, "acceptedAnswer": {"@type": "Answer", "text": a}} for q, a in faq]})
    title = f"{u['name']} Electricity Rates: Real Costs for Your Usage ({now:%B %Y})"
    desc = f"Compare {len(plans)} {u['name']} electricity plans by what you'd actually pay, not the advertised 1,000 kWh rate. Updated {stamp}."
    page = f'''<!DOCTYPE html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1,viewport-fit=cover">
<title>{e(title)}</title><meta name="description" content="{e(desc)}"><link rel="canonical" href="{SITE}/{u["slug"]}/">
<link rel="preconnect" href="https://fonts.googleapis.com"><link href="https://fonts.googleapis.com/css2?family=Figtree:wght@400;500;600;700;800&display=swap" rel="stylesheet">
<link rel="stylesheet" href="/site.css"><script type="application/ld+json">{ld}</script></head><body>
<header class="band"><div class="wrap"><div class="top"><a class="logo" href="/"><svg width="30" height="30" viewBox="0 0 30 30" aria-hidden="true"><circle cx="15" cy="15" r="15" fill="#ffc933"/><path d="M16.5 5 8 17h6l-1.5 8L22 13h-6.2z" fill="#0f2d52"/></svg>True Electricity Rates</a><nav><a href="/">Find my plan</a></nav></div>
<h1>{e(u["name"])} electricity rates: what you'd really pay</h1>
<p class="lede">{e(u["name"])} delivers power to {e(u["cities"])}. Here are today's cheapest plans ranked by real cost for three kinds of homes, not by the advertised 1,000 kWh rate.</p>
<a class="cta" href="/?zip={u["zip"]}&amp;tdu={code}">See plans for your exact usage →</a>
<div class="facts"><div><b>{len(plans)}</b><span>residential plans</span></div><div><b>{len(fixed12)}</b><span>fixed for 12+ months</span></div>{f'<div><b>{dl[0]:.2f}¢ + ${dl[1]:.2f}</b><span>delivery per kWh + per month</span></div>' if dl else ''}<div><b>{stamp}</b><span>prices last updated</span></div></div>
</div></header>
<main>
<section class="band"><div class="wrap"><h2>Cheapest {e(u["name"])} plans by home size</h2><p class="sub">Fixed-rate plans of 12 months or more, ranked by average monthly cost over a full year of Texas weather, delivery included, before taxes.</p><div class="tabs">{"".join(cards)}</div>
<p class="note">Ranks use a typical North Texas seasonal pattern between the mild and hot months shown. Your own bills will differ. <a href="/?zip={u["zip"]}&amp;tdu={code}">Enter your usage or snap your bill</a> for your exact ranking.</p></div></section>
{f'<section class="band alt"><div class="wrap"><h2>The lowest advertised rate ranks #{ai} here</h2><p class="sub">For {ART[hlabel]} ({hlo:,}–{hhi:,} kWh a month) in {e(u["name"])}\'s area, here is what the cheapest-looking plan really costs.</p>{trap}</div></section>' if trap else ''}
<section class="band"><div class="wrap faq"><h2>{e(u["name"])} questions</h2>{fq}</div></section>
<section class="band alt"><div class="wrap"><h2>Other Texas utility areas</h2><div class="others">{"".join(f'<a href="/{v["slug"]}/">{e(v["name"])}</a>' for k, v in allu if k != code)}</div></div></section>
</main>
<footer class="band"><div class="wrap"><p><b>True Electricity Rates</b></p><p>Plans and prices from Power to Choose, refreshed every 3 hours. Costs include {e(u["name"])} delivery charges and exclude taxes. Not affiliated with the Public Utility Commission of Texas or Power to Choose.</p></div></footer>
</body></html>'''
    os.makedirs(os.path.join(OUT, u["slug"]), exist_ok=True)
    open(os.path.join(OUT, u["slug"], "index.html"), "w").write(page)
    urls.append(f"{SITE}/{u['slug']}/")
    print(u["name"], len(plans), "plans; lowest advertised ranks", ai)
today = now.date().isoformat()
open(os.path.join(OUT, "sitemap.xml"), "w").write('<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n' +
    "".join(f"  <url><loc>{x}</loc><lastmod>{today}</lastmod><changefreq>daily</changefreq></url>\n" for x in urls) + "</urlset>\n")
open(os.path.join(OUT, "robots.txt"), "w").write(f"User-agent: *\nDisallow: /go/\nDisallow: /api/\nSitemap: {SITE}/sitemap.xml\n")
