// Second Look feedback inbox: a write-only endpoint for reports, a signed-in inbox, and a weekly digest.
import { EmailMessage } from "cloudflare:email";

const KINDS = {
  broke: "Something broke",
  missed: "A recommendation missed",
  unclear: "Hard to understand",
  idea: "An idea",
  liked: "Something I liked",
  else: "Something else",
};
const SECTIONS = { overview: "Overview", recommendations: "Recommendations", skills: "Skills", habits: "Habits & usage", settings: "Settings" };
const IMPACTS = { minor: "Minor", "in-the-way": "Gets in the way", blocks: "Blocks me" };
// these chips can be sent without a note; the others ask a question that needs an answer
const NOTE_OPTIONAL = new Set(["broke", "missed", "unclear"]);
const NOTE_MAX = 4000;
const IMAGE_MAX = 5 * 1024 * 1024;
const BODY_MAX = IMAGE_MAX + 64 * 1024;
const MAGIC = [
  ["image/png", [0x89, 0x50, 0x4e, 0x47]],
  ["image/jpeg", [0xff, 0xd8, 0xff]],
  ["image/gif", [0x47, 0x49, 0x46, 0x38]],
  ["image/webp", [0x52, 0x49, 0x46, 0x46]],
];

const CORS = {
  "Access-Control-Allow-Origin": "*",
  "Access-Control-Allow-Methods": "POST, OPTIONS",
  "Access-Control-Allow-Headers": "Content-Type",
  "Access-Control-Max-Age": "86400",
};
const json = (status, body) =>
  new Response(JSON.stringify(body), { status, headers: { ...CORS, "Content-Type": "application/json", "Cache-Control": "no-store" } });
const fail = (status, error) => json(status, { ok: false, error });

const worker = {
  async fetch(req, env) {
    const url = new URL(req.url);
    if (url.pathname === "/v1/feedback") {
      if (req.method === "OPTIONS") return new Response(null, { status: 204, headers: CORS });
      if (req.method !== "POST") return fail(405, "method");
      return submit(req, env);
    }
    if (url.pathname === "/inbox" || url.pathname.startsWith("/inbox/")) {
      if (!(await reader(req, env, url))) {
        return new Response("Sign in through Cloudflare Access to read feedback.", { status: 403, headers: { "Cache-Control": "no-store" } });
      }
      return inbox(env, url);
    }
    return new Response("Not found", { status: 404 });
  },
  async scheduled(event, env, ctx) {
    ctx.waitUntil(sendDigest(env));
  },
};
export default worker;

// ---- submissions ----

const text = v => (typeof v === "string" ? v : "");

function sniff(bytes) {
  for (const [type, sig] of MAGIC) if (sig.every((b, i) => bytes[i] === b)) {
    if (type !== "image/webp" || String.fromCharCode(...bytes.slice(8, 12)) === "WEBP") return type;
  }
  return null;
}

function originKind(origin) {
  if (!origin) return "none";
  if (origin === "null") return "file";
  let host;
  try { host = new URL(origin).hostname; } catch { return "other"; }
  if (host === "claude.ai" || host.endsWith(".claude.ai") || host.endsWith("claudeusercontent.com")) return "claude";
  if (host.endsWith("github.io")) return "hosted";
  if (host === "localhost" || host === "127.0.0.1") return "local";
  return "other";
}

async function submit(req, env) {
  if (env.LIMIT) {
    const { success } = await env.LIMIT.limit({ key: req.headers.get("CF-Connecting-IP") || "unknown" });
    if (!success) return fail(429, "rate");
  }
  if (Number(req.headers.get("Content-Length") || 0) > BODY_MAX) return fail(413, "size");
  let form;
  try { form = await req.formData(); } catch { return fail(400, "form"); }

  const id = text(form.get("id"));
  const kind = text(form.get("kind"));
  const section = text(form.get("section")) || null;
  const impact = text(form.get("impact")) || null;
  const note = text(form.get("note")).trim();
  if (!/^[0-9a-f-]{32,36}$/i.test(id)) return fail(400, "id");
  if (!KINDS[kind]) return fail(400, "kind");
  if (section && !SECTIONS[section]) return fail(400, "section");
  if (impact && !IMPACTS[impact]) return fail(400, "impact");
  if (note.length > NOTE_MAX) return fail(400, "note");

  const image = form.get("image");
  let imageKey = null, imageType = null, bytes = null;
  if (image && typeof image !== "string" && image.size) {
    if (image.size > IMAGE_MAX) return fail(413, "size");
    bytes = new Uint8Array(await image.arrayBuffer());
    imageType = sniff(bytes);
    if (!imageType) return fail(400, "image");
    imageKey = `shots/${id}`;
  }
  if (!note && !imageKey && !NOTE_OPTIONAL.has(kind)) return fail(400, "empty");

  if (imageKey) await env.SHOTS.put(imageKey, bytes, { httpMetadata: { contentType: imageType } });
  else await env.SHOTS.delete(`shots/${id}`); // a retry without the image removes the earlier one

  const now = new Date().toISOString();
  await env.DB.prepare(
    `INSERT INTO feedback (id, kind, section, impact, note, image_key, image_type, origin, created_at, updated_at)
     VALUES (?1, ?2, ?3, ?4, ?5, ?6, ?7, ?8, ?9, ?9)
     ON CONFLICT(id) DO UPDATE SET kind = excluded.kind, section = excluded.section, impact = excluded.impact,
       note = excluded.note, image_key = excluded.image_key, image_type = excluded.image_type, updated_at = excluded.updated_at`
  ).bind(id, kind, section, impact, note, imageKey, imageType, originKind(req.headers.get("Origin")), now).run();
  return json(200, { ok: true, id });
}

// ---- the inbox: only the author, signed in through Cloudflare Access ----

const b64url = s => Uint8Array.from(atob(s.replace(/-/g, "+").replace(/_/g, "/") + "===".slice((s.length + 3) % 4)), c => c.charCodeAt(0));

async function reader(req, env, url) {
  // local development only: wrangler dev on this machine, with DEV_INBOX=1 in .dev.vars
  if (env.DEV_INBOX === "1" && (url.hostname === "localhost" || url.hostname === "127.0.0.1")) return "dev";
  const team = env.ACCESS_TEAM_DOMAIN, aud = env.ACCESS_AUD;
  const token = req.headers.get("Cf-Access-Jwt-Assertion");
  if (!team || !aud || !token) return null;
  try {
    const [h, p, s] = token.split(".");
    const header = JSON.parse(new TextDecoder().decode(b64url(h)));
    const claims = JSON.parse(new TextDecoder().decode(b64url(p)));
    const certs = await fetch(`https://${team}/cdn-cgi/access/certs`, { cf: { cacheTtl: 3600 } }).then(r => r.json());
    const jwk = (certs.keys || []).find(k => k.kid === header.kid);
    if (!jwk || header.alg !== "RS256") return null;
    const key = await crypto.subtle.importKey("jwk", jwk, { name: "RSASSA-PKCS1-v1_5", hash: "SHA-256" }, false, ["verify"]);
    const valid = await crypto.subtle.verify("RSASSA-PKCS1-v1_5", key, b64url(s), new TextEncoder().encode(`${h}.${p}`));
    const auds = Array.isArray(claims.aud) ? claims.aud : [claims.aud];
    if (!valid || !auds.includes(aud) || claims.iss !== `https://${team}` || claims.exp * 1000 < Date.now()) return null;
    return claims.email || "access";
  } catch {
    return null;
  }
}

const esc = s => String(s ?? "").replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/"/g, "&quot;");

async function inbox(env, url) {
  const shot = url.pathname.match(/^\/inbox\/shots\/([0-9a-f-]{32,36})$/i);
  if (shot) {
    const obj = await env.SHOTS.get(`shots/${shot[1]}`);
    if (!obj) return new Response("Not found", { status: 404 });
    return new Response(obj.body, { headers: {
      "Content-Type": obj.httpMetadata?.contentType || "application/octet-stream",
      "Content-Security-Policy": "default-src 'none'", "X-Content-Type-Options": "nosniff", "Cache-Control": "private, no-store",
    } });
  }
  if (url.pathname === "/inbox/digest") {
    const d = await buildDigest(env);
    return new Response(d ? d.body : "Nothing new since the last digest.", { headers: { "Content-Type": "text/plain; charset=utf-8", "Cache-Control": "no-store" } });
  }
  if (url.pathname !== "/inbox") return new Response("Not found", { status: 404 });

  const { results } = await env.DB.prepare("SELECT * FROM feedback ORDER BY created_at DESC LIMIT 500").all();
  const rows = results.map(r => `<tr>
    <td>${esc(r.created_at.slice(0, 16).replace("T", " "))}${r.digested_at ? "" : " <b>New</b>"}</td>
    <td>${esc(KINDS[r.kind])}${r.impact ? `<br><span>${esc(IMPACTS[r.impact])}</span>` : ""}</td>
    <td>${esc(SECTIONS[r.section] || "")}</td>
    <td class="note">${esc(r.note)}</td>
    <td>${r.image_key ? `<a href="/inbox/shots/${esc(r.id)}"><img src="/inbox/shots/${esc(r.id)}" alt="Screenshot"></a>` : ""}</td>
    <td><span>${esc(r.origin)}</span></td></tr>`).join("");
  const page = `<!doctype html><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Feedback inbox</title>
<style>body{margin:0;padding:24px 16px;background:#0a0a0a;color:#fafafa;font:14px/20px system-ui,sans-serif}
h1{margin:0 0 16px;font-size:20px;line-height:28px}table{width:100%;border-collapse:collapse}
th,td{padding:12px 8px;text-align:left;vertical-align:top}tr+tr td,thead+tbody tr:first-child td{border-top:1px solid rgb(255 255 255/.1)}
th{color:#a1a1a1;font-weight:500}span{color:#a1a1a1}b{color:#f2a7b8;font-weight:500}.note{white-space:pre-wrap;overflow-wrap:anywhere}
img{width:120px;height:80px;object-fit:cover;border-radius:4px}a{color:#f2a7b8}</style>
<h1>Feedback inbox · ${results.length}</h1>
${results.length ? `<table><thead><tr><th>Received (UTC)</th><th>About</th><th>Part</th><th>Note</th><th>Screenshot</th><th>From</th></tr></thead><tbody>${rows}</tbody></table>` : "<p>No feedback yet.</p>"}`;
  return new Response(page, { headers: {
    "Content-Type": "text/html; charset=utf-8", "Cache-Control": "no-store",
    "Content-Security-Policy": "default-src 'none'; img-src 'self'; style-src 'unsafe-inline'",
  } });
}

// ---- the weekly digest: one email, only when something new arrived ----

async function buildDigest(env) {
  const cutoff = new Date().toISOString();
  const { results } = await env.DB.prepare(
    "SELECT * FROM feedback WHERE digested_at IS NULL AND updated_at <= ?1 ORDER BY created_at"
  ).bind(cutoff).all();
  if (!results.length) return null;
  // blocking breakages first, then the chips in the popover's order
  const order = ["broke:blocks", ...Object.keys(KINDS)];
  const groupOf = r => (r.kind === "broke" && r.impact === "blocks" ? "broke:blocks" : r.kind);
  const title = g => (g === "broke:blocks" ? "Something broke · Blocks me" : KINDS[g]);
  const lines = [`${results.length} new since the last digest.`, "", `Review them: ${env.INBOX_URL || "(set INBOX_URL)"}`];
  for (const g of order) {
    const items = results.filter(r => groupOf(r) === g);
    if (!items.length) continue;
    lines.push("", `${title(g)} (${items.length})`);
    for (const r of items) {
      const where = [SECTIONS[r.section], g !== "broke:blocks" && r.impact ? IMPACTS[r.impact] : null].filter(Boolean).join(" · ");
      const note = r.note.replace(/\s+/g, " ").slice(0, 160) + (r.note.length > 160 ? "…" : "");
      lines.push(`- ${[where, note || "(no note)"].filter(Boolean).join(": ")}${r.image_key ? " [screenshot]" : ""}`);
    }
  }
  return { cutoff, count: results.length, body: lines.join("\n") + "\n" };
}

export async function sendDigest(env) {
  const d = await buildDigest(env);
  if (!d) return { sent: 0 };
  if (env.MAIL && env.DIGEST_FROM && env.DIGEST_TO) {
    const raw = [
      `From: Second Look feedback <${env.DIGEST_FROM}>`,
      `To: ${env.DIGEST_TO}`,
      `Subject: Second Look feedback: ${d.count} new`,
      `Date: ${new Date().toUTCString()}`,
      `Message-ID: <${crypto.randomUUID()}@${env.DIGEST_FROM.split("@")[1]}>`,
      "MIME-Version: 1.0",
      "Content-Type: text/plain; charset=utf-8",
      "Content-Transfer-Encoding: 8bit",
      "",
      d.body,
    ].join("\r\n");
    await env.MAIL.send(new EmailMessage(env.DIGEST_FROM, env.DIGEST_TO, raw));
  } else {
    console.log("digest not emailed: MAIL, DIGEST_FROM or DIGEST_TO is missing\n" + d.body);
    return { sent: 0, body: d.body };
  }
  await env.DB.prepare("UPDATE feedback SET digested_at = ?1 WHERE digested_at IS NULL AND updated_at <= ?1").bind(d.cutoff).run();
  return { sent: d.count };
}
