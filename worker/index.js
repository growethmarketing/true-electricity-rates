// True Electricity Rates — small server piece for the bill reader.
// Everything except /api/* is served straight from public/ by Cloudflare.
// The bill image is sent to Claude, read once, and never stored or logged.

const MODEL = "claude-haiku-5-5";
const MAX_BYTES = 5 * 1024 * 1024;
const PROMPT = `This is a photo, screenshot or PDF of a residential electricity bill, most likely from Texas.
Reply with ONE valid JSON object and nothing else, shaped exactly like this example:
{"is_bill": true, "provider": "TXU Energy", "plan_name": "Simple Rate 12", "utility": "Oncor",
 "usage_history": [{"month": "0000-08", "kwh": 975}, {"month": "0000-09", "kwh": 850}],
 "usage_estimated": true, "this_bill_kwh": null, "this_bill_month": null,
 "price_per_kwh_cents": null, "contract_start": null, "contract_end": null,
 "plan_codes": [], "service_days": null, "current_charges": null,
 "charges": [{"label": "Base Charge", "amount": 9.95}, {"label": "Energy Charge 985 kWh @ 14.2¢", "amount": 139.87}]}
Rules:
- is_bill is true for any electricity bill, including sample or template bills with placeholder values.
- usage_history: one entry per month shown. Use printed kWh numbers when they exist. If the bill only has a bar chart
  with a kWh axis, read each bar's height against the axis labels (to about the nearest 25 kWh) and set usage_estimated true.
  month is "YYYY-MM"; use "0000-MM" when the year isn't shown. List months in the order shown, including repeats.
- price_per_kwh_cents: the average price per kWh printed on the bill, in cents, or null.
- contract_start and contract_end: "YYYY-MM" or null.
- plan_codes: any product code, offer code, plan ID, rate code or EFL/fact-sheet version printed on the bill, exactly as printed
  (for example "ONXSIMVL1212BO" or "EFL Version 5070361"). Never an account number, meter number, invoice number or ESI ID. [] if none.
- this_bill_kwh and this_bill_month: the kWh billed in the current period and the month it ended ("YYYY-MM").
- service_days: days in the current billing period, or null.
- current_charges: total electricity charges for the current period in dollars, including taxes, NOT including past-due or previous balance.
- charges: each line item of the current period's electricity charges as printed (label and dollars; credits negative),
  including delivery/TDU charges, bill credits, taxes and fees. [] if the bill has no itemized charges.
- Use null for anything not shown or shown only as a placeholder like XXX.
- Never include names, addresses, account numbers, meter numbers or ESI IDs.`;

const json = (obj, status = 200) => new Response(JSON.stringify(obj), {
  status, headers: { "content-type": "application/json", "cache-control": "no-store" } });

function b64(bytes) {
  let s = "";
  for (let i = 0; i < bytes.length; i += 0x8000) s += String.fromCharCode.apply(null, bytes.subarray(i, i + 0x8000));
  return btoa(s);
}

const num = (x) => (typeof x === "number" && isFinite(x) ? x : null);
const ym = (x) => (typeof x === "string" && /^\d{4}-(0[1-9]|1[0-2])$/.test(x) ? x : null);
const str = (x) => (typeof x === "string" ? x.slice(0, 80) : null);

async function readBill(request, env) {
  if (request.method !== "POST") return json({ error: "Use POST" }, 405);
  if (!env.ANTHROPIC_API_KEY) return json({ error: "Bill reading isn't switched on yet." }, 503);
  if (env.BILL_LIMITER) {
    const ip = request.headers.get("cf-connecting-ip") || "anon";
    const { success } = await env.BILL_LIMITER.limit({ key: ip });
    if (!success) return json({ error: "Too many bills at once. Try again in a minute." }, 429);
  }
  let file;
  try { file = (await request.formData()).get("bill"); } catch { return json({ error: "No file received." }, 400); }
  if (!file || typeof file === "string") return json({ error: "No file received." }, 400);
  const type = file.type || "";
  const isPdf = type === "application/pdf";
  if (!isPdf && !/^image\/(jpeg|png|webp|gif)$/.test(type)) return json({ error: "Please upload a photo (JPG or PNG) or a PDF." }, 415);
  if (file.size > MAX_BYTES) return json({ error: "That file is over 5 MB. Try a smaller photo or screenshot." }, 413);

  const data = b64(new Uint8Array(await file.arrayBuffer()));
  const block = isPdf
    ? { type: "document", source: { type: "base64", media_type: "application/pdf", data } }
    : { type: "image", source: { type: "base64", media_type: type, data } };
  const r = await fetch("https://api.anthropic.com/v1/messages", {
    method: "POST",
    headers: { "x-api-key": env.ANTHROPIC_API_KEY, "anthropic-version": "2023-06-01", "content-type": "application/json" },
    body: JSON.stringify({ model: MODEL, max_tokens: 2500, messages: [{ role: "user", content: [block, { type: "text", text: PROMPT }] }] }),
  });
  if (!r.ok) return json({ error: "We couldn't read that bill right now. Try again, or enter your usage instead." }, 502);
  const out = ((await r.json()).content || []).map((c) => c.text || "").join("");
  let b = null;
  try { b = JSON.parse(out.slice(out.indexOf("{"), out.lastIndexOf("}") + 1).replace(/\/\/[^\n"]*\n/g, "\n").replace(/,\s*([}\]])/g, "$1")); } catch {}
  const dbg = new URL(request.url).searchParams.has("debug") ? { raw: out.slice(0, 600) } : {};
  if (!b) return json({ error: "We couldn't read that bill. Try a clearer photo, or enter your usage instead.", ...dbg }, 422);
  if (b.is_bill === false) return json({ error: "That doesn't look like an electricity bill. Try a clearer photo, or enter your usage instead.", ...dbg }, 422);
  // Pass back only the numbers we need; nothing identifying.
  const hist = (Array.isArray(b.usage_history) ? b.usage_history : [])
    .map((h) => ({ month: ym(h && h.month), kwh: num(h && h.kwh) }))
    .filter((h) => h.month && h.kwh && h.kwh > 0 && h.kwh < 20000).slice(0, 24);
  return json({
    provider: str(b.provider), plan_name: str(b.plan_name), utility: str(b.utility),
    usage_history: hist, usage_estimated: !!b.usage_estimated, this_bill_kwh: num(b.this_bill_kwh), this_bill_month: ym(b.this_bill_month),
    price_per_kwh_cents: num(b.price_per_kwh_cents), contract_start: ym(b.contract_start), contract_end: ym(b.contract_end),
    plan_codes: (Array.isArray(b.plan_codes) ? b.plan_codes : []).map(str).filter((c) => c && !/^\d{12,}$/.test(c)).slice(0, 6),
    service_days: num(b.service_days), current_charges: num(b.current_charges),
    charges: (Array.isArray(b.charges) ? b.charges : []).map((c) => ({ label: str(c && c.label), amount: num(c && c.amount) }))
      .filter((c) => c.label && c.amount !== null && Math.abs(c.amount) < 10000).slice(0, 20),
  });
}

// /api/read-efl : the shopper's own fact sheet, when we can't find their plan. Same privacy rules: read once, never stored.
const EFL_PROMPT = `This is a Texas Electricity Facts Label (EFL), as a PDF, photo or screenshot.
Reply with ONE JSON object and nothing else:
{"is_efl": true, "provider": "", "plan_name": "", "utility": "", "version": "",
 "energy_tiers": [{"from_kwh": 0, "to_kwh": null, "cents": 9.5}], "base_monthly": 0, "tdu_cents_per_kwh": 0, "tdu_monthly": 0,
 "credits": [{"min_kwh": 1000, "max_kwh": null, "amount": 100}], "min_usage_fee": null, "avg_cents": [0, 0, 0]}
Rules: energy_tiers is the provider energy charge in cents per kWh, one row per tier (to_kwh null = no limit; if a charge applies only
above N kWh add a 0-cent row from 0 to N). base_monthly is the provider's monthly/base charge in dollars. tdu_* are the utility delivery
charges as stated (0 if not stated). credits are usage bill credits in dollars (rows add up). min_usage_fee is {"below_kwh": n, "amount": n} or null.
version is the EFL version/product code printed on it. avg_cents is the average price at 500, 1000 and 2000 kWh from its table.
Convert dollars per kWh to cents. is_efl false if this is not a fact sheet.`;

async function upload(request, env) {
  if (request.method !== "POST") return json({ error: "Use POST" }, 405);
  if (!env.ANTHROPIC_API_KEY) return json({ error: "Reading isn't switched on yet." }, 503);
  if (env.BILL_LIMITER) {
    const { success } = await env.BILL_LIMITER.limit({ key: request.headers.get("cf-connecting-ip") || "anon" });
    if (!success) return json({ error: "Too many uploads at once. Try again in a minute." }, 429);
  }
  let file;
  try { file = (await request.formData()).get("file") ; } catch { return json({ error: "No file received." }, 400); }
  if (!file || typeof file === "string") return json({ error: "No file received." }, 400);
  const type = file.type || "";
  if (type !== "application/pdf" && !/^image\/(jpeg|png|webp|gif)$/.test(type)) return json({ error: "Please upload a PDF, JPG or PNG." }, 415);
  if (file.size > MAX_BYTES) return json({ error: "That file is over 5 MB." }, 413);
  const data = b64(new Uint8Array(await file.arrayBuffer()));
  return type === "application/pdf" ? { type: "document", source: { type: "base64", media_type: type, data } }
    : { type: "image", source: { type: "base64", media_type: type, data } };
}

async function readEfl(request, env) {
  const block = await upload(request, env);
  if (block instanceof Response) return block;
  const r = await fetch("https://api.anthropic.com/v1/messages", {
    method: "POST",
    headers: { "x-api-key": env.ANTHROPIC_API_KEY, "anthropic-version": "2023-06-01", "content-type": "application/json" },
    body: JSON.stringify({ model: MODEL, max_tokens: 1500, messages: [{ role: "user", content: [block, { type: "text", text: EFL_PROMPT }] }] }),
  });
  if (!r.ok) return json({ error: "We couldn't read that fact sheet right now. Try again in a minute." }, 502);
  const out = ((await r.json()).content || []).map((c) => c.text || "").join("");
  let e = null;
  try { e = JSON.parse(out.slice(out.indexOf("{"), out.lastIndexOf("}") + 1).replace(/,\s*([}\]])/g, "$1")); } catch {}
  if (!e || e.is_efl === false) return json({ error: "That doesn't look like an Electricity Facts Label. It's usually a one-page PDF on your provider's website or in your welcome email." }, 422);
  const n0 = (x) => num(x) || 0;
  const tiers = (Array.isArray(e.energy_tiers) ? e.energy_tiers : []).map((t) => ({ from_kwh: n0(t.from_kwh), to_kwh: num(t.to_kwh), cents: n0(t.cents) })).slice(0, 6);
  const creds = (Array.isArray(e.credits) ? e.credits : []).map((c) => ({ min_kwh: n0(c.min_kwh), max_kwh: num(c.max_kwh), amount: n0(c.amount) })).filter((c) => c.amount).slice(0, 6);
  const fee = e.min_usage_fee && num(e.min_usage_fee.amount) ? { below_kwh: n0(e.min_usage_fee.below_kwh), amount: n0(e.min_usage_fee.amount) } : null;
  return json({ provider: str(e.provider), plan_name: str(e.plan_name), utility: str(e.utility), version: str(e.version),
    avg_cents: (Array.isArray(e.avg_cents) ? e.avg_cents : []).map(num).slice(0, 3),
    e: { energy_tiers: tiers.length ? tiers : [{ from_kwh: 0, to_kwh: null, cents: 0 }], base_monthly: n0(e.base_monthly),
         tdu_cents_per_kwh: n0(e.tdu_cents_per_kwh), tdu_monthly: n0(e.tdu_monthly), credits: creds, min_usage_fee: fee } });
}

let PLAN_CACHE = null, PLAN_AT = 0;
async function planById(request, env, id) {
  if (!PLAN_CACHE || Date.now() - PLAN_AT > 10 * 60 * 1000) {
    const r = await env.ASSETS.fetch(new Request(new URL("/plans.json", request.url)));
    PLAN_CACHE = new Map((await r.json()).map((p) => [String(p.id), p])); PLAN_AT = Date.now();
  }
  return PLAN_CACHE.get(String(id));
}

// /go/<planId>?r=<rank>&f=1 : count the click, then send the shopper to the provider's own signup page.
async function go(request, env, ctx, id) {
  const p = await planById(request, env, id).catch(() => null);
  if (!p || !/^https?:\/\//.test(p.enroll || "")) return Response.redirect(new URL("/", request.url).toString(), 302);
  const q = new URL(request.url).searchParams;
  const ua = request.headers.get("user-agent") || "";
  const ref = request.headers.get("referer") || "";
  // Count only real shoppers: a browser that came from one of our own pages, not a crawler.
  const fromUs = /^https:\/\/(www\.)?trueelectricityrates\.com\//.test(ref);
  if (env.DB && fromUs && !/bot|crawl|spider|preview|headless/i.test(ua)) {
    ctx.waitUntil((async () => {
      // Anonymous visitor tag (hashed IP + browser + day; the IP itself is never stored) to drop bursts:
      // a person clicks one Sign up button, a robot clicks them all in the same second.
      const day = new Date().toISOString().slice(0, 10);
      const raw = new TextEncoder().encode((request.headers.get("cf-connecting-ip") || "") + "|" + ua + "|" + day);
      const vh = [...new Uint8Array(await crypto.subtle.digest("SHA-256", raw))].slice(0, 8).map(b => b.toString(16).padStart(2, "0")).join("");
      const recent = await env.DB.prepare("SELECT count(*) AS n FROM clicks WHERE vh = ? AND ts > datetime('now', '-10 seconds')").bind(vh).first();
      if (recent && recent.n > 0) return;
      await env.DB.prepare("INSERT INTO clicks (plan_id, provider, plan, tdu, rank, featured, country, referrer, vh) VALUES (?,?,?,?,?,?,?,?,?)")
        .bind(String(p.id), p.rep, p.n, p.tdu || "oncor", parseInt(q.get("r") || "0", 10) || null, q.get("f") === "1" ? 1 : 0,
              (request.cf && request.cf.country) || null, ref.slice(0, 200), vh).run();
    })().catch(() => {}));
  }
  return new Response(null, { status: 302, headers: { location: p.enroll, "cache-control": "no-store", "referrer-policy": "no-referrer-when-downgrade" } });
}

// AI search referrals: count visits that arrive from an AI assistant (ChatGPT, Perplexity, Gemini, Copilot, Claude...).
// Stores only the AI tool's name, the page, the country and the day; nothing about the person.
const AI_SOURCES = [["chatgpt", /(^|\.)(chatgpt\.com|chat\.openai\.com|openai\.com)$/], ["perplexity", /(^|\.)perplexity\.ai$/],
  ["gemini", /(^|\.)gemini\.google\.com$/], ["copilot", /(^|\.)copilot\.microsoft\.com$/], ["claude", /(^|\.)claude\.ai$/],
  ["you.com", /(^|\.)you\.com$/], ["meta-ai", /(^|\.)meta\.ai$/], ["deepseek", /(^|\.)deepseek\.com$/], ["grok", /(^|\.)grok\.com$/]];
function aiSource(request, url) {
  const utm = (url.searchParams.get("utm_source") || "").toLowerCase();
  for (const [name, re] of AI_SOURCES) if (utm && (re.test(utm) || utm.includes(name))) return [name, "utm"];
  let host = "";
  try { host = new URL(request.headers.get("referer") || "").hostname; } catch {}
  for (const [name, re] of AI_SOURCES) if (host && re.test(host)) return [name, "referrer"];
  return null;
}
function logAi(request, env, ctx, url) {
  if (!env.DB || request.method !== "GET" || !(request.headers.get("accept") || "").includes("text/html")) return;
  if (/bot|crawl|spider|preview|headless/i.test(request.headers.get("user-agent") || "")) return;
  const s = aiSource(request, url);
  if (!s) return;
  ctx.waitUntil(env.DB.prepare("INSERT INTO ai_visits (source, page, country, how) VALUES (?,?,?,?)")
    .bind(s[0], url.pathname.slice(0, 200), (request.cf && request.cf.country) || null, s[1]).run().catch(() => {}));
}

export default {
  async fetch(request, env, ctx) {
    const url = new URL(request.url);
    // One address for Google: send www and the old workers.dev link to trueelectricityrates.com
    // ...and plain http:// to https://
    if (url.hostname === "www.trueelectricityrates.com" || url.hostname.endsWith(".workers.dev") || url.protocol === "http:") {
      url.hostname = "trueelectricityrates.com"; url.protocol = "https:";
      return Response.redirect(url.toString(), 301);
    }
    const m = url.pathname.match(/^\/go\/([\w-]+)$/);
    if (m) return go(request, env, ctx, m[1]);
    if (url.pathname === "/api/read-bill") {
      try { return await readBill(request, env); }
      catch { return json({ error: "Something went wrong reading that bill. Enter your usage instead." }, 500); }
    }
    if (url.pathname === "/api/read-efl") {
      try { return await readEfl(request, env); }
      catch { return json({ error: "Something went wrong reading that fact sheet." }, 500); }
    }
    logAi(request, env, ctx, url);
    return env.ASSETS.fetch(request);
  },
};
