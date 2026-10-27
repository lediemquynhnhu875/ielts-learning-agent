"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import type { NavItem } from "./nav-items";
import { isActive } from "./nav-items";

type NavListProps = {
  items: NavItem[];
  collapsed: boolean;
  reportCount: number;
  /** Bỏ qua usePathname, dùng làm fallback của Suspense khi đường dẫn chưa biết lúc prerender. */
  pathname?: string | null;
};

export function NavList(props: Omit<NavListProps, "pathname">) {
  const pathname = usePathname();
  return <NavLinks {...props} pathname={pathname} />;
}

export function NavLinks({ items, collapsed, reportCount, pathname }: NavListProps) {
  return (
    <nav aria-label="Điều hướng chính" className={`flex flex-col gap-1.5 ${collapsed ? "items-center" : ""}`}>
      {items.map((item) => {
        const active = pathname ? isActive(pathname, item.href) : false;
        const Icon = item.icon;
        const badge = item.showReportBadge && reportCount > 0;
        return (
          <Link
            key={item.href}
            href={item.href}
            aria-current={active ? "page" : undefined}
            aria-label={collapsed ? item.label : undefined}
            title={collapsed ? item.label : undefined}
            className={[
              "relative flex items-center gap-3 rounded-[18px] text-[15px] transition-colors",
              collapsed ? "h-12 w-14 justify-center" : "px-4 py-[13px]",
              active
                ? "bg-orange font-bold text-navy-deep shadow-[0_8px_20px_rgb(235_164_94/0.4),inset_0_1px_0_rgb(255_255_255/0.5)]"
                : "font-medium text-cream/80 hover:bg-white/10 hover:text-cream",
            ].join(" ")}
          >
            <Icon size={collapsed ? 21 : 20} />
            {!collapsed && <span className="flex-1">{item.label}</span>}
            {badge &&
              (collapsed ? (
                <span
                  className="absolute right-2.5 top-2 size-2.5 rounded-full bg-orange ring-2 ring-navy"
                  aria-label={`${reportCount} câu chờ xử lý`}
                />
              ) : (
                <span className="grid h-[22px] min-w-[22px] place-items-center rounded-full bg-orange px-1.5 text-xs font-bold text-navy-deep">
                  {reportCount}
                </span>
              ))}
          </Link>
        );
      })}
    </nav>
  );
}
