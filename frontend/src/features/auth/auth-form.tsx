"use client";

import Link from "next/link";
import { useState } from "react";

type AuthFormProps = { mode: "login" | "signup" };

export function AuthForm({ mode }: AuthFormProps) {
  const signup = mode === "signup";
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [success, setSuccess] = useState("");

  async function submit(formData: FormData) {
    setBusy(true);
    setError("");
    try {
      const response = await fetch(`/api/study/auth/${mode}`, {
        method: "POST",
        headers: { "content-type": "application/json" },
        body: JSON.stringify({
          email: formData.get("email"),
          password: formData.get("password"),
          ...(signup ? { display_name: formData.get("display_name") } : {}),
        }),
      });
      const result = await response.json();
      if (!response.ok) throw new Error(result.message ?? "Không thể đăng nhập.");
      setSuccess(signup
        ? `Đăng ký thành công. Learner ${result.user.external_ref ?? "mới"} bắt đầu chưa có lịch sử.`
        : "Đăng nhập thành công.");
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "Không kết nối được Study API.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <section className="glass mx-auto mt-10 max-w-lg rounded-[32px] p-7 md:p-9">
      <p className="text-xs font-bold uppercase tracking-[.18em] text-muted">IELTS Agent · tài khoản demo</p>
      <h1 className="mt-2 text-3xl font-extrabold">{signup ? "Tạo tài khoản người học" : "Đăng nhập"}</h1>
      <p className="mt-2 text-sm text-muted">
        {signup
          ? "Tài khoản mới có mục tiêu học mặc định và chưa có lịch sử. Study Planner sẽ lập kế hoạch khởi đầu cân bằng, rồi cá nhân hóa sau các buổi học đầu tiên."
          : "Đăng nhập vào learner đã gắn với tài khoản này."}
      </p>
      {success ? (
        <div role="status" className="mt-6 rounded-2xl bg-status-correct/10 p-4 text-sm text-status-correct-text">
          <p>{success}</p>
          <button type="button" onClick={() => window.location.assign("/study")} className="mt-4 rounded-full bg-navy px-5 py-3 font-bold text-cream">
            Vào StudyFlow
          </button>
        </div>
      ) : <form onSubmit={(event) => { event.preventDefault(); void submit(new FormData(event.currentTarget)); }} className="mt-6 space-y-4">
        {signup && (
          <label className="block text-sm font-semibold">
            Tên hiển thị
            <input name="display_name" required maxLength={100} autoComplete="name" className="mt-1 block w-full rounded-2xl border border-white bg-white/80 px-4 py-3" />
          </label>
        )}
        <label className="block text-sm font-semibold">
          Email
          <input name="email" type="email" required maxLength={254} autoComplete="email" className="mt-1 block w-full rounded-2xl border border-white bg-white/80 px-4 py-3" />
        </label>
        <label className="block text-sm font-semibold">
          Mật khẩu {signup && <span className="font-normal text-muted">(ít nhất 8 ký tự)</span>}
          <input name="password" type="password" required minLength={signup ? 8 : 1} autoComplete={signup ? "new-password" : "current-password"} className="mt-1 block w-full rounded-2xl border border-white bg-white/80 px-4 py-3" />
        </label>
        {error && <p role="alert" className="rounded-xl bg-status-rejected/10 px-4 py-3 text-sm text-status-rejected-text">{error}</p>}
        <button disabled={busy} className="w-full rounded-full bg-orange px-5 py-3 font-bold text-navy-deep disabled:opacity-50">
          {busy ? "Đang xử lý…" : signup ? "Đăng ký tài khoản" : "Đăng nhập"}
        </button>
      </form>}
      <p className="mt-5 text-sm text-muted">
        {signup ? "Đã có tài khoản? " : "Chưa có tài khoản? "}
        <Link className="font-bold text-navy underline" href={signup ? "/login" : "/register"}>
          {signup ? "Đăng nhập" : "Đăng ký"}
        </Link>
      </p>
    </section>
  );
}
