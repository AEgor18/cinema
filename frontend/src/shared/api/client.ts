export class ApiError extends Error {
  constructor(
    public status: number,
    message: string,
  ) {
    super(message);
  }
}

export async function api<T>(
  path: string,
  options: RequestInit = {},
  token?: string,
): Promise<T> {
  const headers = new Headers(options.headers);
  if (options.body) headers.set("Content-Type", "application/json");
  if (token) headers.set("Authorization", `Bearer ${token}`);
  const response = await fetch(`/backend${path}`, {
    ...options,
    headers,
    cache: "no-store",
  });
  if (!response.ok) {
    const payload = await response.json().catch(() => null);
    const messages: Record<string, string> = {
      "Invalid credentials": "Проверьте логин, пароль и подтверждение почты.",
      "Seat hold has no seats": "У брони больше нет доступных мест.",
    };
    const detail = typeof payload?.detail === "string" ? payload.detail : null;
    throw new ApiError(
      response.status,
      detail
        ? (messages[detail] ?? detail)
        : response.status === 422
          ? "Проверьте заполненные поля."
          : `Ошибка запроса (${response.status}).`,
    );
  }
  return response.status === 204 ? (undefined as T) : response.json();
}
