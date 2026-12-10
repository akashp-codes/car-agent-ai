
const ALLOWED_METHODS = new Set([
  "GET",
  "POST",
  "PUT",
  "PATCH",
  "OPTIONS",
  "HEAD",
]);

const FORWARDED_HEADERS = [
  "accept",
  "content-type",
  "cookie",
  "authorization",
  "x-csrf-token",
  "x-admin-key",
  "x-customer-token",
];

export default async function handler(req, res) {
  if (!ALLOWED_METHODS.has(req.method)) {
    res.setHeader("Allow", [...ALLOWED_METHODS].join(", "));
    return res.status(405).json({ detail: "Method not allowed." });
  }

  const incomingUrl = new URL(
    req.url,
    `https://${req.headers.host || "localhost"}`
  );

  let backendPath;
  let backendSearch;

  if (incomingUrl.pathname === "/api/proxy") {
    const originalPath = incomingUrl.searchParams.get("proxyPath");

    if (!originalPath || originalPath.startsWith("/") || originalPath.split("/").some(part => part === "." || part === "..")) {
      return res.status(400).json({ detail: "Invalid proxy path." });
    }

    backendPath = `/api/${originalPath}`;
    const forwardedParams = new URLSearchParams(incomingUrl.searchParams);
    forwardedParams.delete("proxyPath");
    backendSearch = forwardedParams.toString() ? `?${forwardedParams.toString()}` : "";
  } else if (incomingUrl.pathname.startsWith("/api/")) {
    backendPath = incomingUrl.pathname;
    backendSearch = incomingUrl.search;
  } else {
    return res.status(404).json({ detail: "Not found." });
  }

  const backendUrl = process.env.BACKEND_URL;
  const proxySecret = process.env.BACKEND_PROXY_SECRET;

  if (!backendUrl || !proxySecret) {
    return res.status(503).json({
      detail: "Backend proxy is not configured.",
    });
  }

  let backendBase;

  try {
    backendBase = new URL(backendUrl);
  } catch {
    return res.status(500).json({
      detail: "Invalid backend configuration.",
    });
  }

  if (
    backendBase.protocol !== "https:" ||
    backendBase.username ||
    backendBase.password ||
    backendBase.pathname !== "/" ||
    backendBase.search ||
    backendBase.hash
  ) {
    return res.status(500).json({
      detail: "Invalid backend configuration.",
    });
  }

  const targetUrl = new URL(
    `${backendPath}${backendSearch}`,
    backendBase.origin
  );

  const headers = new Headers();

  for (const name of FORWARDED_HEADERS) {
    const value = req.headers[name];

    if (typeof value === "string") {
      headers.set(name, value);
    }
  }

  headers.set("X-Backend-Proxy-Secret", proxySecret);

  let body;

  if (!["GET", "HEAD"].includes(req.method)) {
    if (Buffer.isBuffer(req.body)) {
      body = req.body;
    } else if (typeof req.body === "string") {
      body = req.body;
    } else if (req.body !== undefined) {
      body = JSON.stringify(req.body);
    }
  }

  try {
    const upstream = await fetch(targetUrl, {
      method: req.method,
      headers,
      body,
      redirect: "manual",
      cache: "no-store",
    });

    const excludedHeaders = new Set([
      "connection",
      "keep-alive",
      "proxy-authenticate",
      "proxy-authorization",
      "te",
      "trailers",
      "transfer-encoding",
      "upgrade",
      "content-encoding",
      "content-length",
    ]);

    for (const [name, value] of upstream.headers) {
      const lowerName = name.toLowerCase();

      if (
        !excludedHeaders.has(lowerName) &&
        lowerName !== "set-cookie"
      ) {
        res.setHeader(name, value);
      }
    }

    if (typeof upstream.headers.getSetCookie === "function") {
      const cookies = upstream.headers.getSetCookie();

      if (cookies.length > 0) {
        res.setHeader("Set-Cookie", cookies);
      }
    } else {
      const cookie = upstream.headers.get("set-cookie");

      if (cookie) {
        res.setHeader("Set-Cookie", cookie);
      }
    }

    res.setHeader("Cache-Control", "no-store");
    res.statusCode = upstream.status;

    if (req.method === "HEAD") {
      return res.end();
    }

    const responseBody = Buffer.from(
      await upstream.arrayBuffer()
    );

    return res.end(responseBody);
  } catch {
    return res.status(502).json({
      detail: "Backend service is temporarily unavailable.",
    });
  }
}

