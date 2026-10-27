import type { ComponentType, SVGProps } from "react";
import type { Role } from "@/mock-data/session";
import { BotIcon, ChartIcon, FlagIcon, GridIcon, HomeIcon, SettingsIcon } from "@/components/icons";

export type NavItem = {
  href: string;
  label: string;
  icon: ComponentType<SVGProps<SVGSVGElement> & { size?: number }>;
  /** Chỉ hiện với các vai trò này; bỏ trống là hiện cho mọi người. */
  roles?: Role[];
  /** Hiện badge số câu bị báo sai. */
  showReportBadge?: boolean;
};

export const navItems: NavItem[] = [
  { href: "/", label: "Trang chủ", icon: HomeIcon },
  { href: "/exercises", label: "Kho đề", icon: GridIcon },
  { href: "/reports", label: "Câu bị báo sai", icon: FlagIcon, roles: ["teacher"], showReportBadge: true },
  { href: "/agent", label: "AI Agent", icon: BotIcon },
  { href: "/stats", label: "Thống kê", icon: ChartIcon },
  { href: "/settings", label: "Cài đặt", icon: SettingsIcon },
];

export function isActive(pathname: string, href: string) {
  return href === "/" ? pathname === "/" : pathname === href || pathname.startsWith(`${href}/`);
}
