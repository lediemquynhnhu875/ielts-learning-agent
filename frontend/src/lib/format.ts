const parts = new Intl.DateTimeFormat("en-GB", {
  timeZone: "Asia/Ho_Chi_Minh",
  hour: "2-digit",
  minute: "2-digit",
  day: "2-digit",
  month: "2-digit",
  year: "numeric",
  hourCycle: "h23",
});

const fields = (value: string | number) => Object.fromEntries(parts.formatToParts(new Date(value)).map((x) => [x.type, x.value]));

/** Ngày giờ theo quy ước giao diện: giờ trước, ngày sau, có năm — `HH:mm dd/MM/yyyy`. Nhận chuỗi ISO hoặc mốc ms. */
export function formatDateTime(value: string | number): string {
  const p = fields(value);
  return `${p.hour}:${p.minute} ${p.day}/${p.month}/${p.year}`;
}

/** Chỉ giờ phút `HH:mm`, giờ Việt Nam. */
export function formatTime(value: string | number): string {
  const p = fields(value);
  return `${p.hour}:${p.minute}`;
}

/** Giờ phút kèm ngày tháng, không có năm — `HH:mm dd/MM`; cho chỗ hẹp như thanh chọn lượt làm. */
export function formatDayTime(value: string | number): string {
  const p = fields(value);
  return `${p.hour}:${p.minute} ${p.day}/${p.month}`;
}

const dayParts = new Intl.DateTimeFormat("en-GB", {
  timeZone: "Asia/Ho_Chi_Minh",
  day: "2-digit",
  month: "2-digit",
  year: "numeric",
});

/** Chỉ ngày `dd/MM/yyyy`, giờ Việt Nam. Chuỗi `yyyy-MM-dd` được hiểu là ngày theo giờ Việt Nam. */
export function formatDate(value: string | number): string {
  const date = typeof value === "string" && /^\d{4}-\d{2}-\d{2}$/.test(value) ? `${value}T12:00:00+07:00` : value;
  const p = Object.fromEntries(dayParts.formatToParts(new Date(date)).map((x) => [x.type, x.value]));
  return `${p.day}/${p.month}/${p.year}`;
}

const weekdayNames = ["Chủ nhật", "Thứ hai", "Thứ ba", "Thứ tư", "Thứ năm", "Thứ sáu", "Thứ bảy"];

/** Tên thứ trong tuần của ngày `yyyy-MM-dd`. */
export function weekdayName(isoDate: string): string {
  return weekdayNames[new Date(`${isoDate}T12:00:00+07:00`).getUTCDay()];
}

/** Số ngày từ `from` tới `to` (cả hai dạng `yyyy-MM-dd`). */
export function daysBetween(from: string, to: string): number {
  return Math.round((Date.parse(`${to}T00:00:00Z`) - Date.parse(`${from}T00:00:00Z`)) / 86_400_000);
}

/** Band một chữ số thập phân; `null` hiện "—" (ui-rules mục 2: không vẽ band chưa có thành số). */
export function formatBand(band: number | null | undefined): string {
  return band === null || band === undefined ? "—" : band.toFixed(1);
}
