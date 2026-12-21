import { beijingFilterToUtc, beijingInputPlaceholder, formatBeijingTime } from "./dateTime";

test.each([
  "2026-12-16T14:54:15.857+00:00",
  "2026-12-16T14:54:15.857Z",
  "2026-12-16T22:54:15.857+08:00",
  "2026-12-16T23:54:15.857+09:00",
  "2026-12-16 22:54:15",
])("formats equivalent instants once, without double shifting: %s", (value) => {
  expect(formatBeijingTime(value)).toBe("2026-12-16 22:54:15（北京时间）");
});

test("handles day/year rollover and midnight without 24:00", () => {
  expect(formatBeijingTime("2026-12-31T16:00:00Z")).toBe("2027-01-01 00:00:00（北京时间）");
  expect(beijingInputPlaceholder(new Date("2026-12-16T14:54:15Z"))).toBe("2026-12-16 22:54");
});

test.each([undefined, null, "", "not-a-time", "2026-12-16T30:00:00Z"])("invalid or absent records use a placeholder: %s", (value) => {
  expect(formatBeijingTime(value)).toBe("—");
});

test("filter input uses Beijing time, including previous UTC day, without editing original data", () => {
  expect(beijingFilterToUtc("2026-12-16T22:54")).toBe("2026-12-16T14:54:00.000Z");
  expect(beijingFilterToUtc("2027-01-01T00:00")).toBe("2026-12-31T16:00:00.000Z");
  expect(() => beijingFilterToUtc("bad")).toThrow("北京时间");
  expect(() => beijingFilterToUtc("2026-12-16T30:00")).toThrow("北京时间");
});
