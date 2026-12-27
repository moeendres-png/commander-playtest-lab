// The files are served by Cloudflare itself. Only addresses without a file arrive here: the start
// address gets the frame, everything else is a 404. Cloudflare Access stands in front of both.
export default {
  async fetch(request, env) {
    const url = new URL(request.url);
    if (url.pathname !== "/" || !["GET", "HEAD"].includes(request.method)) return new Response("Nicht gefunden", { status: 404 });
    return env.ASSETS.fetch(new Request(new URL("/shell.html", url), request));
  },
};
