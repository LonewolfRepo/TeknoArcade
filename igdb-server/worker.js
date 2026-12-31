// TeknoArcade's IGDB server (a Cloudflare Worker): it adds the secret key to the questions the app asks IGDB, so the
// key isn't in the app. It answers only the questions teknoarcade/igdb.py asks, keeps the answers, and writes nothing
// down about who asked.
// shortcut: no limit per visitor, so someone could use up IGDB's 4 requests a second; add Cloudflare's rate limit then.
const QUESTION = /^(search "[^"\\]{1,120}"; )?fields [a-z_.,]{1,2000}; where platforms = \([\d,]{1,400}\)( & total_rating_count > \d+ & version_parent = null; sort total_rating(_count)? desc)?; limit \d{1,3};$/;
const DAY = 86400;

async function token(env, fresh) {
  const kept = fresh ? null : await env.CACHE.get("token");
  if (kept) return kept;
  const form = new URLSearchParams({ client_id: env.IGDB_CLIENT_ID, client_secret: env.IGDB_CLIENT_SECRET, grant_type: "client_credentials" });
  const r = await fetch("https://id.twitch.tv/oauth2/token", { method: "POST", body: form });
  if (!r.ok) throw new Error(`Twitch answered ${r.status}`);
  const got = await r.json();
  await env.CACHE.put("token", got.access_token, { expirationTtl: Math.max(60, got.expires_in - 3600) });
  return got.access_token;
}

async function ask(env, question) {
  let key = await token(env, false), r;
  for (let turn = 0; turn < 4; turn++) {
    r = await fetch("https://api.igdb.com/v4/games", {
      method: "POST", body: question, headers: { "Client-ID": env.IGDB_CLIENT_ID, Authorization: `Bearer ${key}`, Accept: "application/json" } });
    if (r.ok) return r.text();
    if (r.status === 401 && turn === 0) key = await token(env, true);
    else if (r.status === 429) await new Promise((done) => setTimeout(done, 500 * (turn + 1)));
    else break;
  }
  throw new Error(`IGDB answered ${r.status}`);
}

const answer = (text, status = 200) => new Response(text, { status, headers: { "Content-Type": "application/json" } });

export default {
  async fetch(request, env) {
    const question = request.method === "POST" ? await request.text() : "";
    if (question.length > 3000 || !QUESTION.test(question)) return answer('{"error":"Not a question TeknoArcade asks."}', 400);
    const sum = await crypto.subtle.digest("SHA-256", new TextEncoder().encode(question));
    const name = "q:" + [...new Uint8Array(sum)].map((b) => b.toString(16).padStart(2, "0")).join("");
    const { value, metadata } = await env.CACHE.getWithMetadata(name);
    const days = question.startsWith("search") ? 30 : 7;
    if (value && Date.now() - metadata.at < days * DAY * 1000) return answer(value);
    try {
      const text = await ask(env, question);
      try {
        await env.CACHE.put(name, text, { expirationTtl: 90 * DAY, metadata: { at: Date.now() } });
      } catch {} // the free plan's writes for today are used up
      return answer(text);
    } catch (e) {
      return value ? answer(value) : answer(JSON.stringify({ error: e.message }), 502); // an old answer beats none
    }
  },
};
