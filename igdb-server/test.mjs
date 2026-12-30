// node igdb-server/test.mjs: the server against made-up Twitch and IGDB answers
import assert from "node:assert/strict";
import worker from "./worker.js";

const kept = new Map(), asked = [];
const CACHE = {
  get: async (k) => kept.get(k)?.value ?? null,
  getWithMetadata: async (k) => kept.get(k) ?? { value: null, metadata: null },
  put: async (k, value, o = {}) => void kept.set(k, { value, metadata: o.metadata ?? null }),
};
const env = { CACHE, IGDB_CLIENT_ID: "id", IGDB_CLIENT_SECRET: "s3cret" };
let status = 200;
globalThis.fetch = async (url, o) => {
  asked.push(url);
  if (url.includes("twitch")) return Response.json({ access_token: "T", expires_in: 5000000 });
  assert.equal(o.headers.Authorization, "Bearer T");
  return new Response('[{"name":"Contra"}]', { status });
};
const post = (body) => worker.fetch(new Request("https://x/", { method: "POST", body }), env);
const search = 'search "contra"; fields name,cover.image_id; where platforms = (18,99); limit 20;';
const list = "fields name; where platforms = (18) & total_rating_count > 0 & version_parent = null; sort total_rating_count desc; limit 200;";

let r = await post(search);
assert.equal(await r.text(), '[{"name":"Contra"}]');
assert.equal(asked.length, 2);
assert.equal((await post(search)).status, 200);
assert.equal(asked.length, 2); // kept
assert.equal((await post(list)).status, 200);
assert.equal(asked.length, 3); // the token is kept too
for (const bad of ["", "fields *; limit 500;", search + " fields x;", 'search "a"; fields name; where id = 1; limit 1;'])
  assert.equal((await post(bad)).status, 400);
assert.equal((await worker.fetch(new Request("https://x/"), env)).status, 400);
status = 500;
for (const v of kept.values()) if (v.metadata) v.metadata.at = 0;
assert.equal((await post(search)).status, 200); // the old answer
r = await post(search.replace("contra", "gradius"));
assert.equal(r.status, 502);
assert.ok(!(await r.text()).includes("s3cret"));
console.log("ok");
