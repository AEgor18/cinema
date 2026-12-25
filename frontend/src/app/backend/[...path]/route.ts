export const dynamic = "force-dynamic";

const resources = new Set([
  "health",
  "auth",
  "users",
  "films",
  "showtimes",
  "halls",
  "orders",
]);

async function forward(
  request: Request,
  context: { params: Promise<{ path: string[] }> },
) {
  const { path } = await context.params;
  if (
    !resources.has(path[0]) ||
    path.some((segment) => !/^[a-zA-Z0-9_-]+$/.test(segment))
  ) {
    return new Response(null, { status: 404 });
  }
  const method = request.method;
  const headers = new Headers();
  for (const name of [
    "accept",
    "authorization",
    "content-type",
    "idempotency-key",
  ]) {
    const value = request.headers.get(name);
    if (value) headers.set(name, value);
  }
  const upstream = new URL(
    `/${path.join("/")}`,
    process.env.BACKEND_URL ?? "http://127.0.0.1:8000",
  );
  upstream.search = new URL(request.url).search;
  try {
    const response = await fetch(upstream, {
      method,
      headers,
      body: method === "GET" ? undefined : await request.arrayBuffer(),
      cache: "no-store",
      redirect: "error",
      signal: AbortSignal.timeout(15000),
    });
    const responseHeaders = new Headers({ "Cache-Control": "no-store" });
    const contentType = response.headers.get("content-type");
    if (contentType) responseHeaders.set("Content-Type", contentType);
    return new Response(response.body, {
      status: response.status,
      headers: responseHeaders,
    });
  } catch {
    return Response.json(
      { detail: "Сервис временно недоступен. Попробуйте ещё раз." },
      { status: 502 },
    );
  }
}

export { forward as GET, forward as POST, forward as DELETE };
