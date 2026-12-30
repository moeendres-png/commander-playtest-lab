// The optional Cloudflare Access check of the web version (integrations/studio_web/site_worker.js),
// with a key pair made here; no network.
import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";
import { test } from "node:test";
import worker from "../../integrations/studio_web/site_worker.js";

const AUD = "aud-tag-of-the-application";
const RSA = { name: "RSASSA-PKCS1-v1_5", modulusLength: 2048, publicExponent: new Uint8Array([1, 0, 1]), hash: "SHA-256" };
const pair = await crypto.subtle.generateKey(RSA, true, ["sign", "verify"]);
const stranger = await crypto.subtle.generateKey(RSA, true, ["sign", "verify"]);
const publicJwk = { ...(await crypto.subtle.exportKey("jwk", pair.publicKey)), kid: "k1" };

const encode = (value) => Buffer.from(value).toString("base64url");
const now = () => Math.floor(Date.now() / 1000);

async function token(team, claims = {}, { key = pair.privateKey, header = {} } = {}) {
  const head = encode(JSON.stringify({ alg: "RS256", kid: "k1", ...header }));
  const body = encode(JSON.stringify({ iss: `https://${team}`, aud: [AUD], exp: now() + 300, nbf: now() - 5, ...claims }));
  const signature = await crypto.subtle.sign(RSA.name, key, new TextEncoder().encode(`${head}.${body}`));
  return `${head}.${body}.${encode(new Uint8Array(signature))}`;
}

let teams = 0;
// A team domain of its own per case, so that no case sees the keys another one cached.
function setup({ certs = () => Response.json({ keys: [publicJwk] }) } = {}) {
  const team = `team${++teams}.cloudflareaccess.com`;
  const fetched = [];
  globalThis.fetch = async (input) => { fetched.push(String(input)); return certs(); };
  const served = [];
  const ASSETS = {
    async fetch(request) {
      const path = new URL(request.url).pathname;
      served.push(path);
      return ["/shell.html", "/web.json"].includes(path) ? new Response(`file ${path}`) : new Response("", { status: 404 });
    },
  };
  const env = { ASSETS, ACCESS_TEAM_DOMAIN: team, ACCESS_AUD: AUD };
  return { team, env, served, fetched };
}

function ask(env, path, jwt, method = "GET") {
  const headers = jwt === undefined ? {} : { "Cf-Access-Jwt-Assertion": jwt };
  return worker.fetch(new Request(`https://studio.example${path}`, { method, headers }), env);
}

test("a valid token gets the frame and the files", async () => {
  const { team, env, served, fetched } = setup();
  const jwt = await token(team);
  assert.equal(await (await ask(env, "/", jwt)).text(), "file /shell.html");
  assert.equal(await (await ask(env, "/web.json", jwt)).text(), "file /web.json");
  assert.equal((await ask(env, "/none", jwt)).status, 404);
  assert.equal((await ask(env, "/web.json", jwt, "POST")).status, 404);
  assert.deepEqual(served, ["/shell.html", "/web.json", "/none"]);
  assert.deepEqual(fetched, [`https://${team}/cdn-cgi/access/certs`]);
});

test("a single audience given as text is accepted", async () => {
  const { team, env } = setup();
  assert.equal((await ask(env, "/web.json", await token(team, { aud: AUD }))).status, 200);
});

const REFUSED = {
  "no token": async () => undefined,
  "not a token": async () => "abc",
  "wrong audience": (team) => token(team, { aud: ["another"] }),
  "no audience": (team) => token(team, { aud: undefined }),
  "wrong issuer": (team) => token(team, { iss: "https://other.cloudflareaccess.com" }),
  "expired": (team) => token(team, { exp: now() - 1 }),
  "no expiry": (team) => token(team, { exp: undefined }),
  "not yet valid": (team) => token(team, { nbf: now() + 600 }),
  "no not-before": (team) => token(team, { nbf: undefined }),
  "signed with another key": (team) => token(team, {}, { key: stranger.privateKey }),
  "unknown key id": (team) => token(team, {}, { header: { kid: "k2" } }),
  "other algorithm": (team) => token(team, {}, { header: { alg: "none" } }),
};

for (const [name, make] of Object.entries(REFUSED)) {
  test(`403 for the frame and for files: ${name}`, async () => {
    const { team, env, served } = setup();
    const jwt = await make(team);
    for (const path of ["/", "/web.json", "/shell.html"]) assert.equal((await ask(env, path, jwt)).status, 403);
    assert.deepEqual(served, []);
  });
}

const UNREACHABLE = {
  "no connection": () => { throw new TypeError("fetch failed"); },
  "an error status": () => new Response("no", { status: 500 }),
  "not JSON": () => new Response("<html>"),
  "no keys": () => Response.json({}),
};

for (const [name, certs] of Object.entries(UNREACHABLE)) {
  test(`403 when the certificates cannot be read: ${name}`, async () => {
    const { team, env, served } = setup({ certs });
    assert.equal((await ask(env, "/web.json", await token(team))).status, 403);
    assert.deepEqual(served, []);
  });
}

test("an unknown key id fetches the certificates again at most once in 30 seconds", async (t) => {
  t.mock.timers.enable({ apis: ["Date"], now: Date.now() });
  const { team, env, fetched } = setup();
  const good = await token(team);
  const unknown = await token(team, {}, { header: { kid: "k2" } });
  assert.equal((await ask(env, "/web.json", good)).status, 200);
  for (let i = 0; i < 5; i += 1) assert.equal((await ask(env, "/web.json", unknown)).status, 403);
  assert.equal(fetched.length, 1);
  t.mock.timers.tick(31_000);
  assert.equal((await ask(env, "/web.json", unknown)).status, 403);
  assert.equal(fetched.length, 2);
});

test("only one of the two settings refuses everything", async () => {
  for (const missing of ["ACCESS_TEAM_DOMAIN", "ACCESS_AUD"]) {
    const { team, env, served } = setup();
    delete env[missing];
    assert.equal((await ask(env, "/web.json", await token(team))).status, 403);
    assert.deepEqual(served, []);
  }
});

test("without the settings nothing is asked for and the pages are served as before", async () => {
  const { env, served, fetched } = setup();
  delete env.ACCESS_TEAM_DOMAIN;
  delete env.ACCESS_AUD;
  assert.equal((await ask(env, "/")).status, 200);
  assert.equal((await ask(env, "/web.json")).status, 200);
  const unknown = await ask(env, "/none");
  assert.deepEqual([unknown.status, await unknown.text()], [404, "Nicht gefunden"]);
  assert.deepEqual(served, ["/shell.html", "/web.json", "/none"]);
  assert.deepEqual(fetched, []);
});

test("the files go through the Worker, or the check would not cover them", async () => {
  const config = await readFile(new URL("../../integrations/studio_web/wrangler.jsonc", import.meta.url), "utf8");
  assert.equal(JSON.parse(config.replace(/^\s*\/\/.*$/gm, "")).assets.run_worker_first, true);
});

test("Pages: the address with .html stays and the headers come from the build", async () => {
  const source = await readFile(new URL("../../integrations/studio_web/site_worker.js", import.meta.url), "utf8");
  const rules = [{ path: "/*", set: [["X-Frame-Options", "SAMEORIGIN"], ["Content-Security-Policy", "a"]], drop: [] },
    { path: "/worker.js", set: [["Content-Security-Policy", "b"]], drop: ["Content-Security-Policy"] }];
  const filled = source.replace("const HEADER_RULES = [];", `const HEADER_RULES = ${JSON.stringify(rules)};`);
  assert.notEqual(filled, source);
  const { default: pages } = await import(`data:text/javascript;base64,${Buffer.from(filled).toString("base64")}`);
  // The way Pages answers: page.html leads to page, index.html to the folder.
  const files = { "/": "index", "/shell": "shell", "/tisch": "tisch", "/worker.js": "code" };
  const ASSETS = {
    async fetch(request) {
      const { pathname, search } = new URL(request.url);
      if (pathname.endsWith(".html")) return new Response(null, { status: 308, headers: { Location: pathname.replace(/(index)?\.html$/, "") + search } });
      return files[pathname] ? new Response(files[pathname]) : new Response("", { status: 404 });
    },
  };
  const get = async (path) => {
    const answer = await pages.fetch(new Request(`https://studio.example${path}`), { ASSETS });
    return [answer.status, await answer.text(), answer.headers.get("Content-Security-Policy"), answer.headers.get("X-Frame-Options")];
  };
  assert.deepEqual(await get("/"), [200, "shell", "a", "SAMEORIGIN"]);
  assert.deepEqual(await get("/index.html?deck=1"), [200, "index", "a", "SAMEORIGIN"]);
  assert.deepEqual(await get("/tisch.html"), [200, "tisch", "a", "SAMEORIGIN"]);
  assert.deepEqual(await get("/worker.js"), [200, "code", "b", "SAMEORIGIN"]);
  assert.equal((await get("/none"))[0], 404);
  for (const path of ["/", "/tisch.html"]) {
    const refused = await pages.fetch(new Request(`https://studio.example${path}`), { ASSETS, ACCESS_TEAM_DOMAIN: "team.cloudflareaccess.com", ACCESS_AUD: AUD });
    assert.equal(refused.status, 403);
  }
});
