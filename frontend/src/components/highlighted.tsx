/** Tô các đoạn trích trong một văn bản; vị trí theo code point (ui-rules mục 2). Đoạn rỗng hoặc không có trong văn bản bị bỏ qua. */
export function Highlighted({ text, quotes, active = null }: { text: string; quotes: string[]; active?: string | null }) {
  const chars = Array.from(text);
  const marks = new Array<"" | "quote" | "active">(chars.length).fill("");
  for (const quote of quotes) {
    if (!quote) continue;
    const at = text.indexOf(quote);
    if (at < 0) continue;
    const start = Array.from(text.slice(0, at)).length;
    for (let i = start; i < start + Array.from(quote).length; i++) marks[i] = quote === active ? "active" : marks[i] || "quote";
  }
  const parts: { text: string; mark: string }[] = [];
  chars.forEach((ch, i) => {
    const tail = parts.at(-1);
    if (tail && tail.mark === marks[i]) tail.text += ch;
    else parts.push({ text: ch, mark: marks[i] });
  });
  return (
    <p className="whitespace-pre-line text-[16px] leading-relaxed">
      {parts.map((p, i) =>
        p.mark ? (
          <mark key={i} className={p.mark === "active" ? "rounded bg-orange px-0.5 text-navy-deep" : "rounded bg-orange/30 px-0.5 text-inherit"}>
            {p.text}
          </mark>
        ) : (
          <span key={i}>{p.text}</span>
        ),
      )}
    </p>
  );
}
