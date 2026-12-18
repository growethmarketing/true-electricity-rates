import csv, json, re, sys
src, out = sys.argv[1], sys.argv[2]
r=[x for x in csv.reader(open(src,encoding='utf-8-sig')) if len(x)>=29]
h=[c.strip('[]') for c in r[0]]; rows=[dict(zip(h,x)) for x in r[1:]]
OUR_UTM = [("utm_source", "trueelectricityrates"), ("utm_medium", "referral"), ("utm_campaign", "plan_compare")]
def tag(url):
    """Point the three plain UTM fields at our site. Everything else in the link (promo codes, offer ids,
    sid/refid/landingpage values) is left exactly as the provider wrote it, since those can set the price."""
    if not url.startswith("http"): return url
    base, frag = (url.split("#", 1) + [""])[:2]
    path, query = (base.split("?", 1) + [""])[:2]
    keep = [part for part in query.split("&") if part and part.split("=", 1)[0].lower() not in ("utm_source", "utm_medium", "utm_campaign")]
    out = path + "?" + "&".join(keep + [f"{k}={v}" for k, v in OUR_UTM])
    return out + ("#" + frag if frag else "")
def money(s):
    try: return float(s)
    except: return 0.0
TDUS=[('ONCOR','oncor'),('CENTERPOINT','cnp'),('AEP TEXAS CENTRAL','aepc'),('AEP TEXAS NORTH','aepn'),('TEXAS-NEW MEXICO','tnmp'),('LUBBOCK','lpl')]
plans=[]; seen=set(); flagged=[]
def clean(n):
    n=re.sub(r'\s*\(TX\)|,?\s+(LLC|INC|L\.P\.|LP)\.?$','',n.strip(),flags=re.I).strip()
    n=re.sub(r'\s+(LLC|INC)$','',n,flags=re.I)
    if n==n.upper(): n=' '.join(w if w in ('AP','TXU','4CHANGE') else w.capitalize() for w in n.split())
    return n
for x in rows:
    tdu=next((v for k,v in TDUS if k in x['TduCompanyName'].upper()),None)
    if not tdu or x['Language']!='English': continue
    if x['PrePaid']=='True' or x['TimeOfUse']=='True': continue
    p5,p10,p20=(money(x[k]) for k in ('kwh500','kwh1000','kwh2000'))
    if not (p5 and p10 and p20): continue
    key=(tdu,x['RepCompany'].strip().lower(),x['Product'].strip().lower(),p5,p10,p20,x['TermValue'])
    if key in seen: continue
    seen.add(key)
    E5,E10,E20=p5*500,p10*1000,p20*2000
    txt=x['Fees/Credits'] or ''
    plan=dict(id=x['idKey'],tdu=tdu,rep=clean(x['RepCompany']),n=x['Product'].strip(),t=int(x['TermValue'] or 0),
              rt=x['RateType'],ren=int(float(x['Renewable'] or 0)),etf=money(x['CancelFee']),
              rating=int(x['Rating'] or 0) if x['Rating'].isdigit() else 0,
              efl=x['FactsURL'],tos=x['TermsURL'],enroll=tag(x['EnrollURL'] or x['Website']),phone=x['EnrollPhone'],
              newonly=x['NewCustomer']=='TRUE',note=txt[:240],p=[round(p5*100,2),round(p10*100,2),round(p20*100,2)])
    amts=[float(a) for a in re.findall(r'\$\s?(\d+(?:\.\d+)?)',txt)]
    if x['MinUsageFeesCredits']=='TRUE' and amts and 'credit' in txt.lower():
        c1=amts[0]; c2=c1+(amts[1] if len(amts)>1 and '2000' in txt.replace(',','') else 0)
        rate=((E20+c2)-(E10+c1))/1000; base=E5-500*rate; implied=base+1000*rate-E10
        if abs(implied-c1)<=3:
            plan.update(m='credit',r=round(rate,5),b=round(base,3),cr=[[1000,c1]]+([[2000,c2]] if c2>c1 else []))
        else:
            flagged.append((plan['rep'],plan['n'],c1,round(implied,2))); plan['m']='pts'
    else:
        plan['m']='pts'
    plans.append(plan)
json.dump(plans,open(out,'w'),separators=(',',':'))
print(len(plans),'plans;',sum(p['m']=='credit' for p in plans),'modeled credit plans; flagged',flagged)
