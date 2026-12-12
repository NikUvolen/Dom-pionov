function headersFor(options, method) {
  const csrf =
    typeof document === "undefined"
      ? ""
      : document.cookie
          .split("; ")
          .find((v) => v.startsWith("csrf_token="))
          ?.slice(11) || "";
  const headers = new Headers(options.headers || {});
  if (!(options.body instanceof FormData) && !headers.has("Content-Type"))
    headers.set("Content-Type", "application/json");
  if (!["GET", "HEAD"].includes(method) && csrf)
    headers.set("X-CSRF-Token", decodeURIComponent(csrf));
  return headers;
}
export async function request(path, options = {}) {
  const method = (options.method || "GET").toUpperCase();
  if (
    typeof window !== "undefined" &&
    !["GET", "HEAD"].includes(method) &&
    (path.startsWith("/admin/") || path === "/orders")
  ) {
    const headers = new Headers(options.headers || {});
    if (!headers.has("X-Operation"))
      headers.set("X-Operation", crypto.randomUUID());
    options = { ...options, headers };
  }
  let response;
  try {
    response = await fetch("/api/v1" + path, {
      ...options,
      method,
      credentials: "include",
      headers: headersFor(options, method),
    });
  } catch {
    throw new Error("Не удалось связаться с сервером. Проверьте подключение.");
  }
  if (!response.ok) {
    let data;
    try {
      data = await response.json();
    } catch {
      /* No response body. */
    }
    const error = new Error(
      typeof data?.detail === "string"
        ? data.detail
        : `Ошибка сервера (${response.status})`,
    );
    error.status = response.status;
    throw error;
  }
  return response.status === 204 ? null : response.json();
}
