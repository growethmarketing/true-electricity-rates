// True Electricity Rates — small server piece for the bill reader.
// Everything except /api/* is served straight from public/ by Cloudflare.
// The bill image is sent to Claude, read once, and never stored or logged.

const MODEL = "claude-haiku-5-5";
const MAX_BYTES = 5 * 1024 * 1024;
const PROMPT = `This is a photo, screenshot or PDF of a residential electricity bill, most likely from Texas.
Reply with ONE JSON object and nothing else:
{"is_bill": true or false,
 "provider": retail electricity provider name or null,
 "plan_name": plan name or null,
 "utility": delivery utility (e.g. Oncor, CenterPoint) or null,
 "usage_history": [{"month": "YYYY-MM" (use "0000-MM" if the year isn't shown), "kwh": number}],
 "usage_estimated": true if any usage_history values were read off a chart rather than printed numbers,
 "this_bill_kwh": number or null,
 "this_bill_month": "YYYY-MM" or null,
 "price_per_kwh_cents": average price per kWh shown on the bill in cents, or electricity charges divided by kWh for this bill, or null,
 "contract_end": "YYYY-MM" or null}
For usage_history: use printed numbers when they exist. Most Texas bills only show a bar chart with a labeled kWh axis;
in that case read each bar's height against the axis gridlines (to about the nearest 25 kWh) and set usage_estimated to true.
List the months in the order shown; if a month appears twice, list both. Skip bars you can't see clearly.
Ignore placeholder values like XXX.
Do NOT include names, addresses, account numbers, meter or ESI ID numbers.`;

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
    body: JSON.stringify({ model: MODEL, max_tokens: 900, messages: [{ role: "user", content: [block, { type: "text", text: PROMPT }] }] }),
  });
  if (!r.ok) return json({ error: "We couldn't read that bill right now. Try again, or enter your usage instead." }, 502);
  const out = ((await r.json()).content || []).map((c) => c.text || "").join("");
  let b;
  try { b = JSON.parse(out.slice(out.indexOf("{"), out.lastIndexOf("}") + 1)); } catch { b = null; }
  if (!b || !b.is_bill) return json({ error: "That doesn't look like an electricity bill. Try a clearer photo, or enter your usage instead." }, 422);
  // Pass back only the numbers we need; nothing identifying.
  const hist = (Array.isArray(b.usage_history) ? b.usage_history : [])
    .map((h) => ({ month: ym(h && h.month), kwh: num(h && h.kwh) }))
    .filter((h) => h.month && h.kwh && h.kwh > 0 && h.kwh < 20000).slice(0, 24);
  return json({
    provider: str(b.provider), plan_name: str(b.plan_name), utility: str(b.utility),
    usage_history: hist, usage_estimated: !!b.usage_estimated, this_bill_kwh: num(b.this_bill_kwh), this_bill_month: ym(b.this_bill_month),
    price_per_kwh_cents: num(b.price_per_kwh_cents), contract_end: ym(b.contract_end),
  });
}

export default {
  async fetch(request, env) {
    const url = new URL(request.url);
    if (url.pathname === "/api/read-bill") {
      try { return await readBill(request, env); }
      catch { return json({ error: "Something went wrong reading that bill. Enter your usage instead." }, 500); }
    }
    return env.ASSETS.fetch(request);
  },
};
