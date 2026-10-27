"use client";

import Link from "next/link";
import { Suspense, useState } from "react";
import { BookIcon, LoginIcon } from "@/components/icons";
import { roleLabel, type SessionUser } from "@/mock-data/session";
import { navItems } from "./nav-items";
import { NavLinks, NavList } from "./nav-list";

type SidebarProps = {
  user: SessionUser | null;
  reportCount: number;
};

export function Sidebar({ user, reportCount }: SidebarProps) {
  const [collapsed, setCollapsed] = useState(false);
  const items = navItems.filter((item) => !item.roles || (user && item.roles.includes(user.role)));
  const toggleLabel = collapsed ? "Mở rộng thanh bên" : "Thu gọn thanh bên";

  return (
    <aside
      aria-label="Thanh bên"
      className={[
        "glass-navy sticky top-6 flex h-[calc(100vh-3rem)] shrink-0 flex-col gap-[22px] overflow-hidden rounded-[32px] py-[22px] text-cream transition-[width] duration-200",
        collapsed ? "w-[88px] items-center px-3" : "w-[248px] px-4",
      ].join(" ")}
    >
      {/* Ánh cam ở chân và ánh xanh ở mép phải, thuần trang trí */}
      <div
        aria-hidden="true"
        className="pointer-events-none absolute inset-0 bg-[radial-gradient(120px_120px_at_20%_98%,rgb(235_164_94/0.35),transparent),radial-gradient(160px_200px_at_100%_18%,rgb(127_163_224/0.28),transparent),linear-gradient(180deg,rgb(255_255_255/0.1),transparent_22%)]"
      />

      <button
        type="button"
        onClick={() => setCollapsed((v) => !v)}
        aria-label={toggleLabel}
        aria-expanded={!collapsed}
        title={toggleLabel}
        className={`relative flex cursor-pointer items-center gap-3 rounded-2xl text-left ${collapsed ? "" : "px-1.5"}`}
      >
        <span className="grid size-[42px] shrink-0 place-items-center rounded-[14px] bg-cream text-navy">
          <BookIcon size={23} />
        </span>
        {!collapsed && <span className="text-[17px] font-bold">IELTS Agent</span>}
      </button>

      <div className="relative">
        <Suspense fallback={<NavLinks items={items} collapsed={collapsed} reportCount={reportCount} />}>
          <NavList items={items} collapsed={collapsed} reportCount={reportCount} />
        </Suspense>
      </div>

      <div className="relative mt-auto w-full">
        {user ? <UserCard user={user} collapsed={collapsed} /> : <AuthButtons collapsed={collapsed} />}
      </div>
    </aside>
  );
}

function initials(name: string) {
  const parts = name.trim().split(/\s+/);
  const last = parts[parts.length - 1] ?? "";
  const beforeLast = parts[parts.length - 2] ?? "";
  return (beforeLast.charAt(0) + last.charAt(0)).toUpperCase();
}

function UserCard({ user, collapsed }: { user: SessionUser; collapsed: boolean }) {
  const avatar = (
    <span className="grid size-[42px] shrink-0 place-items-center rounded-full bg-linear-135 from-orange-light to-[#e8963f] font-extrabold text-navy-deep ring-2 ring-cream/60">
      {initials(user.name)}
    </span>
  );
  if (collapsed) {
    return (
      <div className="flex justify-center" title={`${user.name}, ${roleLabel[user.role]}`}>
        {avatar}
      </div>
    );
  }
  return (
    <div className="flex items-center gap-3 rounded-[20px] border border-white/15 bg-white/10 p-2.5">
      {avatar}
      <div className="min-w-0 leading-tight">
        <b className="block truncate text-[15px]">{user.name}</b>
        <span className="text-[13px] text-cream/70">{roleLabel[user.role]}</span>
      </div>
    </div>
  );
}

function AuthButtons({ collapsed }: { collapsed: boolean }) {
  if (collapsed) {
    return (
      <div className="flex justify-center">
        <Link
          href="/login"
          aria-label="Đăng nhập"
          title="Đăng nhập"
          className="grid size-12 place-items-center rounded-full bg-orange text-navy-deep"
        >
          <LoginIcon />
        </Link>
      </div>
    );
  }
  return (
    <div className="flex flex-col gap-2">
      <Link href="/login" className="rounded-full bg-orange py-3 text-center text-[15px] font-bold text-navy-deep">
        Đăng nhập
      </Link>
      <Link
        href="/register"
        className="rounded-full border border-cream/50 py-3 text-center text-[15px] font-semibold text-cream hover:bg-white/10"
      >
        Đăng ký
      </Link>
    </div>
  );
}
