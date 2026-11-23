
export function toDateKey(date: Date): string {
  const year = date.getFullYear();
  const month = String(date.getMonth() + 1).padStart(2, "0");
  const day = String(date.getDate()).padStart(2, "0");

  return `${year}-${month}-${day}`;
}

export function getWeekDays(referenceDate: Date): Date[] {
  const monday = new Date(referenceDate);

  // JS: 周日=0、周一=1 ... 周六=6
  // 转换为：周一=0 ... 周日=6
  const offset = (monday.getDay() + 6) % 7;

  monday.setDate(monday.getDate() - offset);
  monday.setHours(0, 0, 0, 0);

  return Array.from({ length: 7 }, (_, index) => {
    const date = new Date(monday);
    date.setDate(monday.getDate() + index);
    return date;
  });
}
