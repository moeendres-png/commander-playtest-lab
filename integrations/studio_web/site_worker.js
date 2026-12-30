// The files are served by Cloudflare itself, but every request passes through here first
// (assets.run_worker_first): the start address gets the frame, a file is handed on, everything
// else is a 404. Cloudflare Access stands in front of all of it. With ACCESS_TEAM_DOMAIN and
// ACCESS_AUD set, the Access token is checked here as well, and nothing is served without it.
const CERTS_MAX_AGE_MS = 10 * 60 * 1000;
// An unknown key id must not trigger a fetch per request: at most one refetch in this time.
const CERTS_MIN_REFETCH_MS = 30 * 1000;
const NOT_BEFORE_LEEWAY_S = 60;
const RSA = { name: "RSASSA-PKCS1-v1_5", hash: "SHA-256" };
const certsByUrl = new Map();

function bytes(part) {
  return Uint8Array.from(atob(part.replace(/-/g, "+").replace(/_/g, "/")), (c) => c.charCodeAt(0));
}

const decoded = (part) => JSON.parse(new TextDecoder().decode(bytes(part)));

async function signingKey(url, kid) {
  let entry = certsByUrl.get(url);
  const age = entry ? Date.now() - entry.at : Infinity;
  const known = entry?.keys.some((key) => key.kid === kid);
  if (age > CERTS_MAX_AGE_MS || (!known && age > CERTS_MIN_REFETCH_MS)) {
    const response = await fetch(url);
    if (!response.ok) return undefined;
    const { keys } = await response.json();
    if (!Array.isArray(keys)) return undefined;
    entry = { keys, at: Date.now() };
    certsByUrl.set(url, entry);
  }
  return entry.keys.find((key) => key.kid === kid);
}

// True only for a current RS256 token of this team for this application; anything else, and any
// error on the way, is false.
async function signedIn(token, domain, audience) {
  try {
    const issuer = `https://${domain.replace(/^https:\/\//, "").replace(/\/+$/, "")}`;
    const parts = token.split(".");
    if (parts.length !== 3) return false;
    const header = decoded(parts[0]);
    const claims = decoded(parts[1]);
    if (header.alg !== "RS256" || typeof header.kid !== "string") return false;
    const now = Date.now() / 1000;
    if (claims.iss !== issuer || ![claims.aud].flat().includes(audience)) return false;
    if (typeof claims.exp !== "number" || claims.exp <= now) return false;
    if (typeof claims.nbf !== "number" || claims.nbf > now + NOT_BEFORE_LEEWAY_S) return false;
    const jwk = await signingKey(`${issuer}/cdn-cgi/access/certs`, header.kid);
    if (!jwk) return false;
    const key = await crypto.subtle.importKey("jwk", jwk, RSA, false, ["verify"]);
    const signed = new TextEncoder().encode(`${parts[0]}.${parts[1]}`);
    return await crypto.subtle.verify(RSA.name, key, bytes(parts[2]), signed);
  } catch {
    return false;
  }
}

// Cloudflare Pages does not apply the file _headers behind a Worker: there the build writes its rules
// in here (scripts/build_studio_web.py --zip). Later rules add to or replace earlier ones.
const HEADER_RULES = [];

function withHeaders(response, pathname) {
  const rules = HEADER_RULES.filter(({ path }) => (path.endsWith("*") ? pathname.startsWith(path.slice(0, -1)) : pathname === path));
  if (!rules.length) return response;
  const answer = new Response(response.body, response);
  for (const { set, drop } of rules) {
    for (const name of drop) answer.headers.delete(name);
    for (const [name, value] of set) answer.headers.set(name, value);
  }
  return answer;
}

// Pages answers page.html with a redirect to page: the address with .html stays, its content is fetched.
async function asset(env, url, request) {
  const response = await env.ASSETS.fetch(new Request(url, request));
  const next = [301, 302, 307, 308].includes(response.status) && response.headers.get("Location");
  return next ? env.ASSETS.fetch(new Request(new URL(next, url), request)) : response;
}

const notFound = () => new Response("Nicht gefunden", { status: 404 });

export default {
  async fetch(request, env) {
    const { ACCESS_TEAM_DOMAIN: domain, ACCESS_AUD: audience } = env;
    // One setting without the other is a mistake: refuse rather than serve unchecked.
    if (domain || audience) {
      const token = request.headers.get("Cf-Access-Jwt-Assertion");
      if (!domain || !audience || !token || !(await signedIn(token, domain, audience))) {
        return new Response("Forbidden", { status: 403, headers: { "Cache-Control": "no-store" } });
      }
    }
    if (!["GET", "HEAD"].includes(request.method)) return notFound();
    const url = new URL(request.url);
    const response = await asset(env, url.pathname === "/" ? new URL("/shell.html", url) : url, request);
    return response.status === 404 ? notFound() : withHeaders(response, url.pathname);
  },
};
