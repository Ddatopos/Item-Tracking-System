// Display and filter in Beijing time, independently of the computer's time zone.
// Offset-free legacy records follow the backend contract: assume UTC+8.
const formatter = new Intl.DateTimeFormat("zh-CN", {
  timeZone: "Asia/Shanghai", year: "numeric", month: "2-digit", day: "2-digit",
  hour: "2-digit", minute: "2-digit", second: "2-digit", hourCycle: "h23",
});

export function parseRecordTime(value: string): Date {
  const normalized = value.trim().replace(" ", "T");
  if (!/^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}(?::\d{2}(?:\.\d+)?)?(?:Z|[+-]\d{2}:\d{2})?$/i.test(normalized)) {
    return new Date(NaN);
  }
  return new Date(/(?:Z|[+-]\d{2}:\d{2})$/i.test(normalized) ? normalized : `${normalized}+08:00`);
}

function beijingParts(date: Date): Record<string, string> {
  return Object.fromEntries(formatter.formatToParts(date).map(({type, value}) => [type, value]));
}

export function formatBeijingTime(value?: string | null): string {
  if (!value) return "—";
  const date = parseRecordTime(value);
  if (!Number.isFinite(date.getTime())) return "—";
  const p = beijingParts(date);
  return `${p.year}-${p.month}-${p.day} ${p.hour}:${p.minute}:${p.second}（北京时间）`;
}

export function beijingInputPlaceholder(date: Date): string {
  const p = beijingParts(date);
  return `${p.year}-${p.month}-${p.day} ${p.hour}:${p.minute}`;
}

export function beijingFilterToUtc(value: string): string {
  // datetime-local has no offset: explicitly interpret the entered clock time as UTC+8.
  if (!/^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}(?::\d{2}(?:\.\d+)?)?$/.test(value)) {
    throw new Error("请输入有效的北京时间");
  }
  const date = parseRecordTime(value);
  if (!Number.isFinite(date.getTime())) throw new Error("请输入有效的北京时间");
  return date.toISOString();
}
