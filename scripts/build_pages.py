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
_CJ = os.path.join(os.path.dirname(os.path.abspath(__file__)), "cities.json")
CITIES = json.load(open(_CJ)) if os.path.exists(_CJ) else []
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
urls = [SITE + "/", SITE + "/why-is-my-electric-bill-so-high/"]
allu = list(U.items())
CTX = {}
def city_links(code=None, skip=None):
    return "".join(f'<a href="/{c["slug"]}/">{e(c["name"])}</a>' for c in CITIES if (code is None or c["tdu"] == code) and c["slug"] != skip)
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
    trap_sec = lambda place: f'<section class="band alt"><div class="wrap"><h2>The lowest advertised rate ranks #{ai} here</h2><p class="sub">For {ART[hlabel]} ({hlo:,}–{hhi:,} kWh a month) in {e(place)}, here is what the cheapest-looking plan really costs.</p>{trap}</div></section>' if trap else ''
    CTX[code] = dict(cards=cards, trap_sec=trap_sec, n=len(plans), n12=len(fixed12), dl=dl, dtext=dtext,
                     avg_best=sorted(fixed12, key=lambda p: yearly(p, months(850, 1800)))[0], avg_use=months(850, 1800))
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
{trap_sec(u["name"] + "'s area")}
<section class="band"><div class="wrap faq"><h2>{e(u["name"])} questions</h2>{fq}</div></section>
{f'<section class="band"><div class="wrap"><h2>Cities</h2><p class="sub">Local plan rankings for cities {e(u["name"])} serves.</p><div class="others">{city_links(code)}</div></div></section>' if city_links(code) else ''}
<section class="band alt"><div class="wrap"><h2>Other Texas utility areas</h2><div class="others">{"".join(f'<a href="/{v["slug"]}/">{e(v["name"])}</a>' for k, v in allu if k != code)}</div></div></section>
</main>
<footer class="band"><div class="wrap"><p><b>True Electricity Rates</b> · <a href="/texas-electricity-rate-report/">Texas Advertised Rate Report</a> · <a href="/why-is-my-electric-bill-so-high/">Why is my bill so high?</a> · <a href="/texas-bill-credit-electricity-plans/">Bill-credit plans guide</a></p><p>Plans and prices from Power to Choose, refreshed every 3 hours. Costs include {e(u["name"])} delivery charges and exclude taxes. Not affiliated with the Public Utility Commission of Texas or Power to Choose.</p></div></footer>
</body></html>'''
    os.makedirs(os.path.join(OUT, u["slug"]), exist_ok=True)
    open(os.path.join(OUT, u["slug"], "index.html"), "w").write(page)
    urls.append(f"{SITE}/{u['slug']}/")
    print(u["name"], len(plans), "plans; lowest advertised ranks", ai)
# ---------- City pages: one per entry in scripts/cities.json, same live rankings as the city's utility page ----------
for c in CITIES:
    code = c["tdu"]; u = U[code]; x = CTX.get(code)
    if not x: continue
    cn = c["name"]; slug = c["slug"]; go = f'/?zip={c["zip"]}&amp;tdu={code}'
    faq = [(f"Who delivers electricity in {cn}?", f"{u['name']} owns the poles and wires in {cn} and handles outages. You buy the electricity itself from a retail provider you choose, and switching providers doesn't change who delivers it."),
           (f"Can I choose my electricity provider in {cn}?", f"Yes. {cn} is in Texas's competitive market, so you can pick from {x['n']} residential plans listed on Power to Choose for {u['name']}'s area today."),
           (f"What is the cheapest electricity plan in {cn}?", f"It depends on how much power you use. Right now, for an average home using 850–1,800 kWh a month, the cheapest fixed plan of 12 months or more is {x['avg_best']['n']} from {x['avg_best']['rep']}, at about {usd(yearly(x['avg_best'], x['avg_use']) / 12)} a month over a full year. Smaller and larger homes get different winners, shown above."),
           ("Why is the advertised rate different from what I pay?", "Advertised rates assume you use exactly 1,000 kWh every month. Bill credits, base charges and tiers make your real price higher or lower depending on how much you actually use each month.")]
    fq = "".join(f"<details><summary>{e(q)}</summary><p>{e(a)}</p></details>" for q, a in faq)
    ld = json.dumps({"@context": "https://schema.org", "@type": "FAQPage", "mainEntity": [
        {"@type": "Question", "name": q, "acceptedAnswer": {"@type": "Answer", "text": a}} for q, a in faq]})
    title = f"{cn} Electricity Rates: Real Costs for Your Usage ({now:%B %Y})"
    desc = f"Compare {x['n']} electricity plans in {cn} by what you'd actually pay at your usage, not the advertised 1,000 kWh rate. {u['name']} delivery included. Updated {stamp}."
    others = city_links(skip=slug)
    page = f'''<!DOCTYPE html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1,viewport-fit=cover">
<title>{e(title)}</title><meta name="description" content="{e(desc)}"><link rel="canonical" href="{SITE}/{slug}/">
<link rel="preconnect" href="https://fonts.googleapis.com"><link href="https://fonts.googleapis.com/css2?family=Figtree:wght@400;500;600;700;800&display=swap" rel="stylesheet">
<link rel="stylesheet" href="/site.css"><script type="application/ld+json">{ld}</script></head><body>
<header class="band"><div class="wrap"><div class="top"><a class="logo" href="/"><svg width="30" height="30" viewBox="0 0 30 30" aria-hidden="true"><circle cx="15" cy="15" r="15" fill="#ffc933"/><path d="M16.5 5 8 17h6l-1.5 8L22 13h-6.2z" fill="#0f2d52"/></svg>True Electricity Rates</a><nav><a href="/">Find my plan</a></nav></div>
<h1>{e(title)}</h1>
<p class="lede">{e(c["intro"])}</p>
<a class="cta" href="{go}">See {e(cn)} plans for your exact usage →</a>
<div class="facts"><div><b>{x["n"]}</b><span>residential plans</span></div><div><b>{x["n12"]}</b><span>fixed for 12+ months</span></div>{f'<div><b>{x["dl"][0]:.2f}¢ + ${x["dl"][1]:.2f}</b><span>{e(u["name"])} delivery per kWh + per month</span></div>' if x["dl"] else ''}<div><b>{stamp}</b><span>prices last updated</span></div></div>
</div></header>
<main>
<section class="band"><div class="wrap"><h2>Cheapest {e(cn)} electricity plans by home size</h2><p class="sub">Fixed-rate plans of 12 months or more available in {e(cn)}, ranked by average monthly cost over a full year of Texas weather, {e(u["name"])} delivery included, before taxes.</p><div class="tabs">{"".join(x["cards"])}</div>
<p class="note">Your own bills will differ. <a href="{go}">Enter your usage or snap your bill</a> for your exact ranking. See all of <a href="/{u["slug"]}/">{e(u["name"])}'s electricity rates</a>.</p></div></section>
{x["trap_sec"](cn)}
<section class="band"><div class="wrap faq"><h2>{e(cn)} electricity questions</h2>{fq}</div></section>
<section class="band alt"><div class="wrap"><h2>More local rates</h2><div class="others"><a href="/{u["slug"]}/">{e(u["name"])} area</a>{others}</div></div></section>
</main>
<footer class="band"><div class="wrap"><p><b>True Electricity Rates</b> · <a href="/texas-electricity-rate-report/">Texas Advertised Rate Report</a> · <a href="/why-is-my-electric-bill-so-high/">Why is my bill so high?</a> · <a href="/texas-bill-credit-electricity-plans/">Bill-credit plans guide</a></p><p>Plans and prices from Power to Choose, refreshed every 3 hours. Costs include {e(u["name"])} delivery charges and exclude taxes. Not affiliated with the Public Utility Commission of Texas or Power to Choose.</p></div></footer>
</body></html>'''
    os.makedirs(os.path.join(OUT, slug), exist_ok=True)
    open(os.path.join(OUT, slug, "index.html"), "w").write(page)
    urls.append(f"{SITE}/{slug}/")
    print("City:", cn, x["n"], "plans; avg-home top:", x["avg_best"]["n"], "-", x["avg_best"]["rep"], usd(yearly(x["avg_best"], x["avg_use"]) / 12) + "/mo")

# ---------- Texas Advertised Rate Report: one data page reporters can cite, rebuilt with every refresh ----------
def build_report():
    slug = "texas-electricity-rate-report"
    real = lambda p, k: bill(p, k) / k * 100
    has_cr = lambda p: bool((p.get("e") or {}).get("credits") or p.get("cr"))
    fx = [p for p in PLANS if p["rt"] == "Fixed" and p["t"] >= 12]
    if not fx: return
    top20 = sorted(fx, key=lambda p: p["p"][1])[:20]
    n_cr20 = sum(1 for p in top20 if has_cr(p))
    n_30 = sum(1 for p in top20 if real(p, 500) >= 1.3 * p["p"][1])
    mult = sorted(real(p, 500) / p["p"][1] for p in top20)[len(top20) // 2]
    apt = months(450, 900); avg = months(850, 1800)
    rows, csv, apt_ranks, extras = [], ["utility,fixed_12mo_plans,lowest_advertised_plan,provider,advertised_cents_1000kwh,real_cents_500kwh,real_cents_2000kwh,apartment_rank,apartment_extra_per_year,best_apartment_plan,best_apartment_provider,average_home_rank"], [], []
    for code, u in U.items():
        f = [p for p in fx if p.get("tdu", "oncor") == code]
        if not f: continue
        adv = min(f, key=lambda p: p["p"][1])
        ra = sorted(f, key=lambda p: yearly(p, apt)); rv = sorted(f, key=lambda p: yearly(p, avg))
        ar, ex, vr = ra.index(adv) + 1, yearly(adv, apt) - yearly(ra[0], apt), rv.index(adv) + 1
        apt_ranks.append((ar, len(f))); extras.append(ex)
        rows.append(f'<tr><td><a href="/{u["slug"]}/">{e(u["name"])}</a></td><td>{e(adv["n"])}<small>{e(adv["rep"])}</small></td><td>{adv["p"][1]:.1f}¢</td>'
                    f'<td class="hot">{real(adv, 500):.1f}¢</td><td>#{ar} of {len(f)}</td><td class="hot">{usd(ex)}</td><td>#{vr} of {len(f)}</td></tr>')
        csv.append(",".join(['"%s"' % x.replace('"', "'") if isinstance(x, str) else str(x) for x in
                    [u["name"], len(f), adv["n"], adv["rep"], round(adv["p"][1], 1), round(real(adv, 500), 1), round(real(adv, 2000), 1), ar, round(ex), ra[0]["n"], ra[0]["rep"], vr]]))
    lead = top20[0]; cr_list = (lead.get("e") or {}).get("credits") or [{"min_kwh": m, "amount": a} for m, a in (lead.get("cr") or [])]
    cliff = None
    if cr_list:
        th = int(min(c["min_kwh"] for c in cr_list if c["amount"] > 0))
        cliff = (th, bill(lead, th - 1), bill(lead, th))
    lo_ex, hi_ex = min(extras), max(extras)
    worst_rank = max(apt_ranks, key=lambda x: x[0] / x[1])
    h1 = f"The ${round(cliff[1] - cliff[2])} kilowatt-hour: what Texas's cheapest-looking electricity plans really cost" if cliff else "What Texas's cheapest-looking electricity plans really cost"
    stats = [
        (f"{n_cr20} of 20", "of the cheapest advertised fixed-rate plans get their low price from a bill credit"),
        (f"{mult:.1f}×", "their advertised price per kWh, for a home using 500 kWh in a month (median of the 20)"),
        (f"#{worst_rank[0]} of {worst_rank[1]}", "where the lowest advertised plan can rank for a small apartment"),
        (f"{usd(lo_ex)}–{usd(hi_ex)}", "a year more than the best plan for that apartment, depending on the utility area"),
    ]
    sx = "".join(f'<div><b>{a}</b><span>{e(b)}</span></div>' for a, b in stats)
    cl = (f'<p>Take <b>{e(lead["n"])}</b> from {e(lead["rep"])}, the lowest advertised fixed-rate plan in Texas today at {lead["p"][1]:.1f}¢ per kWh. '
          f'Use {cliff[0]:,} kWh in a month and the bill is about <b>{usd(cliff[2])}</b>. Use {cliff[0] - 1:,} kWh, one less, and it is about <b>{usd(cliff[1])}</b>. '
          f'The credit is all or nothing.</p>') if cliff else ""
    title = f"Texas Electricity Advertised Rate Report ({now:%B %Y})"
    desc = f"{n_cr20} of the 20 cheapest advertised Texas electricity plans depend on a bill credit. For a small apartment they cost {mult:.1f}× their advertised rate. Data updated {stamp}."
    ld = json.dumps({"@context": "https://schema.org", "@type": "Dataset", "name": title, "description": desc, "url": f"{SITE}/{slug}/",
                     "dateModified": now.date().isoformat(), "creator": {"@type": "Organization", "name": "True Electricity Rates", "url": SITE},
                     "isBasedOn": "https://www.powertochoose.org/", "distribution": {"@type": "DataDownload", "encodingFormat": "text/csv", "contentUrl": f"{SITE}/{slug}/data.csv"}})
    page = f'''<!DOCTYPE html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1,viewport-fit=cover">
<title>{e(title)}</title><meta name="description" content="{e(desc)}"><link rel="canonical" href="{SITE}/{slug}/">
<link rel="preconnect" href="https://fonts.googleapis.com"><link href="https://fonts.googleapis.com/css2?family=Figtree:wght@400;500;600;700;800&display=swap" rel="stylesheet">
<link rel="stylesheet" href="/site.css"><script type="application/ld+json">{ld}</script>
<style>.rt{{width:100%;border-collapse:collapse;font-size:15px;margin:18px 0}}.rt th,.rt td{{text-align:left;padding:10px 8px;border-bottom:1px solid #e3e8ef;vertical-align:top}}.rt th{{font-size:13px;color:#5b6b80;font-weight:600}}.rt small{{display:block;color:#5b6b80}}.rt .hot{{color:#d6336c;font-weight:700}}.tw{{overflow-x:auto}}.cite{{background:#f4f7fb;border-left:4px solid #1668d9;padding:14px 16px;border-radius:6px}}.prose p,.prose li{{max-width:720px;line-height:1.6}}</style></head><body>
<header class="band"><div class="wrap"><div class="top"><a class="logo" href="/"><svg width="30" height="30" viewBox="0 0 30 30" aria-hidden="true"><circle cx="15" cy="15" r="15" fill="#ffc933"/><path d="M16.5 5 8 17h6l-1.5 8L22 13h-6.2z" fill="#0f2d52"/></svg>True Electricity Rates</a><nav><a href="/">Find my plan</a></nav></div>
<p class="note" style="color:#ffc933;font-weight:700;margin:0">Texas Advertised Rate Report · updated {stamp}</p>
<h1>{e(h1)}</h1>
<p class="lede">Power to Choose ranks plans by their price at exactly 1,000 kWh a month. We priced all {len(fx)} fixed-rate plans of 12 months or more at real Texas usage. The cheapest-looking plans are a great deal for some homes and one of the worst for others.</p>
<div class="facts">{sx}</div></div></header>
<main>
<section class="band"><div class="wrap prose"><h2>The bill-credit cliff</h2>
<p>Most of the lowest advertised prices come from a bill credit: a flat discount that only kicks in once you use a set amount of power, usually 1,000 kWh. Because Power to Choose shows the price at exactly 1,000 kWh, those plans land at the top of the list.</p>{cl}
<p>Bigger homes that stay above the line every month do well on these plans. Apartments and small homes rarely reach 1,000 kWh, so they pay the full price month after month. <a href="/texas-bill-credit-electricity-plans/">See who saves and who gets burned on bill-credit plans.</a></p></div></section>
<section class="band alt"><div class="wrap"><h2>By utility area</h2><p class="sub">The lowest advertised fixed-rate plan in each area, what it really costs a small apartment (450–900 kWh a month), and how it ranks for an average home (850–1,800 kWh).</p>
<div class="tw"><table class="rt"><thead><tr><th>Utility area</th><th>Lowest advertised plan</th><th>Advertised</th><th>Real price at 500 kWh</th><th>Apartment rank</th><th>Extra per year, apartment</th><th>Average home rank</th></tr></thead><tbody>{"".join(rows)}</tbody></table></div>
<p class="note"><a href="/{slug}/data.csv">Download this table (CSV)</a></p></div></section>
<section class="band"><div class="wrap prose"><h2>How we did this</h2><ul>
<li>Plans and prices come from the public Power to Choose export, refreshed every 3 hours. This page rebuilds itself each time.</li>
<li>We read each plan's Electricity Facts Label (the provider's official price sheet) to get its energy charges, base fees, bill credits and delivery charges, and checked our math against the prices Power to Choose publishes at 500, 1,000 and 2,000 kWh.</li>
<li>Yearly costs use a Texas seasonal pattern between a mild month and a hot month. Prices include delivery charges and exclude taxes.</li>
<li>Only fixed-rate, English-language residential plans of 12 months or more are included. Prepaid and time-of-use plans are left out.</li></ul>
<div class="cite"><b>Citing this report:</b> Source: True Electricity Rates analysis of Power to Choose data, {stamp}. {SITE}/{slug}/</div>
<p style="margin-top:22px"><a class="cta" href="/">See where every plan ranks for your own usage →</a></p></div></section>
<section class="band alt"><div class="wrap"><h2>Utility areas</h2><div class="others">{"".join(f'<a href="/{v["slug"]}/">{e(v["name"])}</a>' for k, v in allu)}</div></div></section>
</main>
<footer class="band"><div class="wrap"><p><b>True Electricity Rates</b></p><p>Not affiliated with the Public Utility Commission of Texas or Power to Choose.</p></div></footer>
</body></html>'''
    os.makedirs(os.path.join(OUT, slug), exist_ok=True)
    open(os.path.join(OUT, slug, "index.html"), "w").write(page)
    open(os.path.join(OUT, slug, "data.csv"), "w").write("\n".join(csv) + "\n")
    urls.append(f"{SITE}/{slug}/")
    print("Report:", n_cr20, "of top 20 use credits;", f"{mult:.1f}x at 500 kWh; cliff", cliff and round(cliff[1] - cliff[2]))
build_report()

# ---------- Guide: bill-credit plans, who saves and who gets burned (all numbers live from plans.json) ----------
def build_guide():
    slug = "texas-bill-credit-electricity-plans"
    real = lambda p, k: bill(p, k) / k * 100
    crs = lambda p: (p.get("e") or {}).get("credits") or [{"min_kwh": m, "amount": a} for m, a in (p.get("cr") or [])]
    fx = [p for p in PLANS if p["rt"] == "Fixed" and p["t"] >= 12]
    cp = [p for p in fx if any(c["amount"] > 0 for c in crs(p))]
    if not cp: return
    seen, top = set(), []
    for p in sorted(cp, key=lambda p: p["p"][1]):
        if (p["rep"], p["n"]) in seen: continue
        seen.add((p["rep"], p["n"])); top.append(p)
        if len(top) == 8: break
    lead = top[0]; th = int(min(c["min_kwh"] for c in crs(lead) if c["amount"] > 0)); amt = max(c["amount"] for c in crs(lead))
    under, over = bill(lead, th - 1), bill(lead, th)
    top20 = sorted(fx, key=lambda p: p["p"][1])[:20]; n20 = sum(1 for p in top20 if p in cp)
    hot = lambda p, k: ' class="hot"' if real(p, k) >= 1.3 * p["p"][1] else ""
    rows = "".join(f'<tr><td>{e(p["n"])}<small>{e(p["rep"])} · {e(U.get(p.get("tdu", "oncor"), {}).get("name", ""))}</small></td><td>{p["p"][1]:.1f}¢</td>'
                   + "".join(f'<td{hot(p, k)}>{real(p, k):.1f}¢</td>' for k in (500, 750, th - 1, th, 2000)) + "</tr>" for p in top)
    wrows, wins = [], {h[0]: [0, 0] for h in HOMES}
    for code, u in U.items():
        f = [p for p in fx if p.get("tdu", "oncor") == code]
        fc, fn = [p for p in f if p in cp], [p for p in f if p not in cp]
        if not fc or not fn: continue
        cells = []
        for label, lo, hi in HOMES:
            use = months(lo, hi)
            bc, bn = min(fc, key=lambda p: yearly(p, use)), min(fn, key=lambda p: yearly(p, use))
            d = yearly(bn, use) - yearly(bc, use); w = wins[label]
            if d > 0: w[0] += 1; cells.append(f'<td class="win">Credit plan, by {usd(d)}/yr<small>{e(bc["n"])}</small></td>')
            else: w[1] += 1; cells.append(f'<td class="hot">No-credit plan, by {usd(-d)}/yr<small>{e(bn["n"])}</small></td>')
        wrows.append(f'<tr><td><a href="/{u["slug"]}/">{e(u["name"])}</a></td>{"".join(cells)}</tr>')
    na = len(wrows)
    def say(label):
        c, n = wins[label]
        return "credit plans win in every area" if n == 0 else "no-credit plans win in every area" if c == 0 else f"credit plans win in {c} of {na} areas"
    faq = [("What is a bill credit on an electricity plan?", f"It's a flat discount the provider takes off your bill only in months when you use at least a set amount of power. On the cheapest-looking plan in Texas today, that's ${amt:.0f} off once you hit {th:,} kWh. Miss the line by even 1 kWh and you get nothing."),
           ("Why do bill-credit plans look so cheap on Power to Choose?", "Power to Choose sorts plans by their price at exactly 1,000 kWh a month, which is usually right where the credit kicks in. So the credit is baked into the headline number, even though many homes won't get it most months."),
           ("Is a bill-credit plan a good idea for me?", f"It depends on your usage. Right now, for average homes {say('Average Texas home')}; for apartments and small homes {say('Apartment or small home')}; and for large homes {say('Large home')}. A credit pays off when you clear {th:,} kWh nearly every month but don't use so much that a lower per-kWh price wins anyway."),
           ("How do I know if a plan has a bill credit?", "Open the plan's Electricity Facts Label and look for words like \"bill credit\" or \"usage credit.\" A faster tell: compare the 500 kWh and 1,000 kWh prices on Power to Choose. If the 500 kWh price is two or three times higher, there's almost certainly a credit.")]
    fq = "".join(f"<details><summary>{e(q)}</summary><p>{e(a)}</p></details>" for q, a in faq)
    ld = json.dumps({"@context": "https://schema.org", "@type": "FAQPage", "mainEntity": [
        {"@type": "Question", "name": q, "acceptedAnswer": {"@type": "Answer", "text": a}} for q, a in faq]})
    title = f"Texas Bill-Credit Electricity Plans: Who Saves and Who Gets Burned ({now:%B %Y})"
    desc = f"{n20} of the 20 cheapest-looking Texas electricity plans use a bill credit. See who actually saves, who pays 2-3x the advertised rate, and how to tell before you sign. Updated {stamp}."
    stats = [(f"{n20} of 20", "cheapest advertised fixed plans rely on a bill credit"), (f"{len(cp)}", f"fixed 12+ month plans with a credit, out of {len(fx)}"),
             (f"{usd(under - over)}", f"more on {lead['n']} at {th - 1:,} kWh than at {th:,} kWh"), (stamp, "numbers last updated")]
    sx = "".join(f'<div><b>{e(a)}</b><span>{e(b)}</span></div>' for a, b in stats)
    page = f'''<!DOCTYPE html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1,viewport-fit=cover">
<title>{e(title)}</title><meta name="description" content="{e(desc)}"><link rel="canonical" href="{SITE}/{slug}/">
<link rel="preconnect" href="https://fonts.googleapis.com"><link href="https://fonts.googleapis.com/css2?family=Figtree:wght@400;500;600;700;800&display=swap" rel="stylesheet">
<link rel="stylesheet" href="/site.css"><script type="application/ld+json">{ld}</script>
<style>.rt{{width:100%;border-collapse:collapse;font-size:15px;margin:18px 0}}.rt th,.rt td{{text-align:left;padding:10px 8px;border-bottom:1px solid #e3e8ef;vertical-align:top}}.rt th{{font-size:13px;color:#5b6b80;font-weight:600}}.rt small{{display:block;color:#5b6b80;font-weight:400}}.rt .hot{{color:#d6336c;font-weight:700}}.rt .win{{color:#1a7f37;font-weight:700}}.tw{{overflow-x:auto}}.prose p,.prose li{{max-width:720px;line-height:1.6}}</style></head><body>
<header class="band"><div class="wrap"><div class="top"><a class="logo" href="/"><svg width="30" height="30" viewBox="0 0 30 30" aria-hidden="true"><circle cx="15" cy="15" r="15" fill="#ffc933"/><path d="M16.5 5 8 17h6l-1.5 8L22 13h-6.2z" fill="#0f2d52"/></svg>True Electricity Rates</a><nav><a href="/">Find my plan</a></nav></div>
<p class="note" style="color:#ffc933;font-weight:700;margin:0">Guide · numbers update every 3 hours</p>
<h1>Bill-credit electricity plans: who saves and who gets burned</h1>
<p class="lede">Most of the cheapest-looking plans on Power to Choose get their low price from a bill credit. For some Texas homes that's a real deal. For others it's one of the most expensive plans on the list. Here's how to tell which one you are.</p>
<div class="facts">{sx}</div></div></header>
<main>
<section class="band"><div class="wrap prose"><h2>How a bill credit works</h2>
<p>A bill credit is a flat amount knocked off your bill, but only in months when you use at least a set amount of power. Take <b>{e(lead["n"])}</b> from {e(lead["rep"])}, the lowest advertised fixed-rate plan in Texas right now at {lead["p"][1]:.1f}¢ per kWh. It takes ${amt:.0f} off once you reach {th:,} kWh.</p>
<p>Use {th:,} kWh in a month and the bill is about <b>{usd(over)}</b>. Use {th - 1:,} kWh, one less, and it's about <b>{usd(under)}</b>. Same house, same month, {usd(under - over)} difference. The credit is all or nothing.</p>
<p>Power to Choose ranks plans by their price at exactly 1,000 kWh, right where most credits kick in. That's why these plans float to the top, even though plenty of homes won't earn the credit most months.</p></div></section>
<section class="band alt"><div class="wrap"><h2>What the cheapest-looking credit plans really cost</h2><p class="sub">Real price per kWh at different monthly usage, delivery included, before taxes. Red means at least 30% above the advertised rate.</p>
<div class="tw"><table class="rt"><thead><tr><th>Plan</th><th>Advertised</th><th>500 kWh</th><th>750 kWh</th><th>{th - 1:,} kWh</th><th>{th:,} kWh</th><th>2,000 kWh</th></tr></thead><tbody>{rows}</tbody></table></div></div></section>
<section class="band"><div class="wrap"><h2>Who saves and who gets burned</h2><p class="sub">For each utility area and home size: the best credit plan against the best plan without a credit, over a full year of Texas weather.</p>
<div class="tw"><table class="rt"><thead><tr><th>Utility area</th><th>Apartment or small home<small>450–900 kWh a month</small></th><th>Average home<small>850–1,800 kWh a month</small></th><th>Large home<small>1,300–2,900 kWh a month</small></th></tr></thead><tbody>{"".join(wrows)}</tbody></table></div>
<div class="prose"><p><b>Average homes:</b> right now {say("Average Texas home")}. These homes clear {th:,} kWh in most months, and a ${amt:.0f} credit is a big chunk of their bill.</p>
<p><b>Apartments and small homes:</b> right now {say("Apartment or small home")}. In mild months they fall short of {th:,} kWh, pay the full higher energy rate, and never see the credit.</p>
<p><b>Large homes:</b> right now {say("Large home")}. They always earn the credit, but at high usage a low price per kWh adds up to more than a flat ${amt:.0f}.</p></div></div></section>
<section class="band alt"><div class="wrap prose"><h2>How to check before you sign</h2><ol>
<li><b>Look at your last 12 bills,</b> not just one. Find your lowest month. That's the month that decides whether a credit plan works for you.</li>
<li><b>Compare the 500 and 1,000 kWh prices</b> on Power to Choose. If the 500 kWh price is two or three times higher, the plan has a credit.</li>
<li><b>Read the Electricity Facts Label</b> for "bill credit" or "usage credit" and the exact kWh it needs.</li>
<li><b>Or skip the math:</b> <a href="/">enter your usage or snap a photo of your bill</a> and we'll rank every plan by what you'd actually pay.</li></ol></div></section>
<section class="band"><div class="wrap faq"><h2>Bill-credit plan questions</h2>{fq}</div></section>
<section class="band alt"><div class="wrap"><h2>Rates by utility area</h2><div class="others">{"".join(f'<a href="/{v["slug"]}/">{e(v["name"])}</a>' for k, v in allu)}<a href="/texas-electricity-rate-report/">Advertised Rate Report</a></div></div></section>
</main>
<footer class="band"><div class="wrap"><p><b>True Electricity Rates</b> · <a href="/texas-electricity-rate-report/">Texas Advertised Rate Report</a> · <a href="/why-is-my-electric-bill-so-high/">Why is my bill so high?</a></p><p>Plans and prices from Power to Choose, refreshed every 3 hours. Costs include delivery charges and exclude taxes. Not affiliated with the Public Utility Commission of Texas or Power to Choose.</p></div></footer>
</body></html>'''
    os.makedirs(os.path.join(OUT, slug), exist_ok=True)
    open(os.path.join(OUT, slug, "index.html"), "w").write(page)
    urls.append(f"{SITE}/{slug}/")
    print("Guide:", len(cp), "credit plans;", {k: v for k, v in wins.items()})
build_guide()

# Homepage FAQ: questions shoppers ask next, answered with today's numbers (rebuilt every refresh).
def build_home_faq():
    ix = os.path.join(OUT, "index.html")
    if not os.path.exists(ix): return
    import re as _re, statistics as st
    avg = months(850, 1800); tot = sum(avg)
    real = lambda p: yearly(p, avg) / tot * 100
    fixed = lambda t: [p for p in PLANS if p.get("tdu", "oncor") == t and p.get("rt") == "Fixed" and (p.get("t") or 0) >= 12]
    def good(t):
        r = sorted(real(p) for p in fixed(t)); return (r[max(0, len(r) // 10 - 1)], st.median(r), len(r)) if r else None
    on, cn = good("oncor"), good("cnp")
    f12 = [real(p) for p in fixed("oncor") if p.get("t") == 12]; f24 = [real(p) for p in fixed("oncor") if (p.get("t") or 0) >= 24]
    var = [p["p"][1] for p in PLANS if p.get("tdu", "oncor") == "oncor" and p.get("rt") != "Fixed"]
    fx = [p["p"][1] for p in fixed("oncor")]
    etf = [p["etf"] for p in PLANS if p.get("rt") == "Fixed" and (p.get("t") or 0) >= 12 and p.get("etf")]
    dl = {}
    try: dl = json.load(open(os.path.join(OUT, "efl-index.json"))).get("delivery", {})
    except Exception: pass
    c = lambda x: f"{x:.1f}¢"
    Q = [("How do you make money?", "Comparing is free. We don't earn a commission on the plans you see. Providers can pay for a clearly labeled featured spot; it never changes the ranking."),
         ("Where do the plans come from?", "Every plan listed on the state's Power to Choose site, refreshed every 3 hours, with each plan's Electricity Facts Label read for its credits, tiers and fees.")]
    if on and cn:
        Q.append(("What's a good electricity rate in Texas right now?",
          f"For an average Texas home (about 850 kWh in a mild month and 1,800 in August), the cheapest tenth of fixed-rate plans of 12 months or more work out to {c(on[0])} per kWh or less in the Oncor area "
          f"and {c(cn[0])} or less in the CenterPoint area, delivery included, before taxes. The middle plan is {c(on[1])} and {c(cn[1])}. "
          f"That's the real price across a year, not the advertised price at exactly 1,000 kWh, which can look several cents lower. Numbers updated {stamp}."))
    if f12 and f24:
        d = st.median(f24) - st.median(f12)
        Q.append(("Should I pick a 12-month or a 24-month plan?",
          f"Right now the typical 24- to 36-month fixed plan in the Oncor area costs {c(st.median(f24))} per kWh for an average home, versus {c(st.median(f12))} for 12 months "
          f"({'about the same' if abs(d) < 0.3 else f'{abs(d):.1f}¢ {'more' if d > 0 else 'less'}'}). A longer plan protects you from price jumps and means shopping less often; "
          "a 12-month plan keeps you free to move to a better deal sooner. If you might move, check the cancellation fee either way."))
    Q.append(("What happens when my contract ends?",
      "Your provider must send you a notice at least 30 days before it ends. If you do nothing, you usually roll onto a month-to-month rate set by your provider, "
      "which can change every month and is often higher than a new fixed plan. You can switch without a cancellation fee in the last 14 days before the expiration date on that notice. "
      '<a href="/">Compare plans for your usage</a> a few weeks ahead.'))
    if var:
        Q.append(("Is a variable-rate plan ever worth it?",
          "Sometimes, for a short stretch: if you're moving within a few months, or want to avoid a cancellation fee while you shop. The provider can change the price any month, "
          "so a variable plan that's cheap today can jump after a cold snap or a hot summer. For most homes a 12-month-plus fixed plan is the safer default."))
    if etf:
        Q.append(("How much is a cancellation fee, and when can I skip it?",
          f"Most fixed plans charge one; the typical fee on 12-month-plus plans today is {usd(st.median(etf))} (some charge a set amount per month left instead). "
          "Texas rules say you don't pay it if you move and give your provider a forwarding address, or if you switch in the last 14 days before your contract expires. "
          "Month-to-month plans can't charge one."))
    if dl.get("oncor"):
        parts = [f"{U[t]['name']} {v[0]:.2f}¢ per kWh plus ${v[1]:.2f} a month" for t, v in sorted(dl.items()) if t in U]
        Q.append(("How much of my bill is delivery charges?",
          "Your utility charges to deliver power over its poles and wires, and every provider passes that through at the same price. Today's delivery charges: " + "; ".join(parts) +
          ". For a 1,000 kWh month in the Oncor area that's about " + usd(dl["oncor"][0] * 10 + dl["oncor"][1]) + ", before taxes. It changes a couple of times a year."))
    Q.append(("Why is my electric bill so high this month?",
      'The usual culprits: you used more (air conditioning or heat), you just missed a bill credit that only applies above a usage level like 1,000 kWh, or your contract ended and you rolled onto a higher rate. '
      '<a href="/why-is-my-electric-bill-so-high/">Upload your bill</a> and we\'ll show you, line by line, which one it was.'))
    Q += [("Will my power go off if I switch?", "No. Your utility keeps delivering power over the same lines. Only the company that bills you changes."),
          ("Why can't I shop in Austin or San Antonio?", "Those cities run their own utilities, so there's no choice of provider there. The same goes for most electric co-op areas.")]
    body = "\n".join(f'  <details{" open" if i == 0 else ""}><summary>{e(q)}</summary><p>{a}</p></details>' for i, (q, a) in enumerate(Q))
    strip = lambda h: html.unescape(_re.sub(r"<[^>]+>", "", h))
    ld = json.dumps({"@context": "https://schema.org", "@type": "FAQPage", "mainEntity": [
        {"@type": "Question", "name": q, "acceptedAnswer": {"@type": "Answer", "text": strip(a)}} for q, a in Q]}, ensure_ascii=False).replace("</", "<\\/")
    h = open(ix).read()
    n = _re.sub(r"<!--faq-->.*?<!--/faq-->", lambda m: "<!--faq-->\n" + body + "\n  <!--/faq-->", h, flags=_re.S)
    n = _re.sub(r"<!--faqld-->.*?<!--/faqld-->", lambda m: '<!--faqld--><script type="application/ld+json">' + ld + "</script><!--/faqld-->", n, flags=_re.S)
    if n != h: open(ix, "w").write(n)
build_home_faq()

# Homepage footer: keep the city link list in step with cities.json (index.html is hand-written, so swap between markers)
_ix = os.path.join(OUT, "index.html")
if os.path.exists(_ix):
    import re as _re
    _h = open(_ix).read()
    _n = _re.sub(r"<!--cities-->.*?<!--/cities-->", lambda m: "<!--cities-->" + " · ".join(f'<a href="/{c["slug"]}/">{e(c["name"])}</a>' for c in CITIES) + "<!--/cities-->", _h, flags=_re.S)
    if _n != _h: open(_ix, "w").write(_n)

today = now.date().isoformat()
open(os.path.join(OUT, "sitemap.xml"), "w").write('<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n' +
    "".join(f"  <url><loc>{x}</loc><lastmod>{today}</lastmod><changefreq>daily</changefreq></url>\n" for x in urls) + "</urlset>\n")
open(os.path.join(OUT, "robots.txt"), "w").write(f"User-agent: *\nDisallow: /go/\nDisallow: /api/\nSitemap: {SITE}/sitemap.xml\n")
