"use client";

import Link from "next/link";
import { useId, useState } from "react";
import { pillClass } from "@/components/ui";
import { formatBand } from "@/lib/format";

const BANDS = [5, 5.5, 6, 6.5, 7, 7.5, 8, 8.5, 9];
const field = "min-h-11 rounded-[14px] border border-white bg-white/85 px-3 font-normal";

/**
 * Đăng nhập / đăng ký. Backend chưa có tài khoản: form chỉ kiểm tra dữ liệu và báo rõ là chưa nối,
 * phiên đăng nhập vẫn đổi ở `src/mock-data/session.ts`.
 * Đăng ký hỏi band mục tiêu và ngày thi (UC01 tiền điều kiện, có thể bỏ qua).
 */
export function AuthForm({ mode }: { mode: "login" | "register" }) {
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const ids = { name: useId(), email: useId(), password: useId(), target: useId(), date: useId() };
  const register = mode === "register";

  return (
    <form
      noValidate
      className="glass mx-auto flex w-full max-w-[460px] flex-col gap-4 rounded-[32px] px-7 py-8"
      onSubmit={(event) => {
        event.preventDefault();
        const data = new FormData(event.currentTarget);
        const email = String(data.get("email") ?? "").trim();
        const password = String(data.get("password") ?? "");
        setNotice("");
        if (register && !String(data.get("name") ?? "").trim()) return setError("Hãy nhập họ tên.");
        if (!/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(email)) return setError("Email chưa đúng định dạng.");
        if (password.length < 8) return setError("Mật khẩu cần ít nhất 8 ký tự.");
        setError("");
        setNotice(
          register
            ? "Đã kiểm tra thông tin. Hệ thống chưa có tài khoản thật nên chưa tạo được; sau khi có, bạn sẽ vào thẳng bài kiểm tra đầu vào."
            : "Hệ thống chưa có đăng nhập thật. Để xem giao diện người học hay giáo viên, đổi mockSession trong src/mock-data/session.ts.",
        );
      }}
    >
      <h1 className="text-[30px] font-extrabold tracking-tight">{register ? "Đăng ký" : "Đăng nhập"}</h1>
      {register && (
        <label htmlFor={ids.name} className="flex flex-col gap-1.5 text-sm font-semibold">
          Họ tên
          <input id={ids.name} name="name" autoComplete="name" className={field} />
        </label>
      )}
      <label htmlFor={ids.email} className="flex flex-col gap-1.5 text-sm font-semibold">
        Email
        <input id={ids.email} name="email" type="email" autoComplete="email" className={field} />
      </label>
      <label htmlFor={ids.password} className="flex flex-col gap-1.5 text-sm font-semibold">
        Mật khẩu
        <input
          id={ids.password}
          name="password"
          type="password"
          autoComplete={register ? "new-password" : "current-password"}
          className={field}
        />
      </label>
      {register && (
        <div className="grid gap-3 sm:grid-cols-2">
          <label htmlFor={ids.target} className="flex flex-col gap-1.5 text-sm font-semibold">
            Band mục tiêu
            <select id={ids.target} name="target" defaultValue="" className={field}>
              <option value="">Chưa chọn</option>
              {BANDS.map((b) => (
                <option key={b} value={b}>
                  {formatBand(b)}
                </option>
              ))}
            </select>
          </label>
          <label htmlFor={ids.date} className="flex flex-col gap-1.5 text-sm font-semibold">
            Ngày thi dự kiến
            <input id={ids.date} name="examDate" type="date" className={field} />
          </label>
          <p className="text-xs text-muted sm:col-span-2">Có thể bỏ qua; đổi lại bất cứ lúc nào ở Cài đặt.</p>
        </div>
      )}
      {error && (
        <p role="alert" className="text-sm font-semibold text-status-rejected-text">
          {error}
        </p>
      )}
      {notice && (
        <p role="status" className="rounded-[16px] bg-orange/30 px-4 py-3 text-sm text-status-spare-text">
          {notice}
        </p>
      )}
      <button type="submit" className={pillClass("navy")}>
        {register ? "Tạo tài khoản" : "Đăng nhập"}
      </button>
      <p className="text-center text-sm text-muted">
        {register ? "Đã có tài khoản? " : "Chưa có tài khoản? "}
        <Link href={register ? "/login" : "/register"} className="font-semibold text-navy hover:underline">
          {register ? "Đăng nhập" : "Đăng ký"}
        </Link>
      </p>
    </form>
  );
}
