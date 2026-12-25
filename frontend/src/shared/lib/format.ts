export const money = (value: number) =>
  new Intl.NumberFormat("ru-RU").format(value) + " ₽";
export const dateTime = (value: string) =>
  new Intl.DateTimeFormat("ru-RU", {
    dateStyle: "medium",
    timeStyle: "short",
    timeZone: "Europe/Moscow",
  }).format(new Date(value));
export const errorText = (error: unknown) =>
  error instanceof Error ? error.message : "Не удалось выполнить запрос.";
