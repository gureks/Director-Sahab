"use client";

import { useState } from "react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import {
  Bell,
  ChevronRight,
  Clapperboard,
  Coins,
  Kanban,
  LayoutDashboard,
  Menu,
  Palette,
  PanelLeftClose,
  PanelLeftOpen,
  Rss,
  Sparkles,
  TrendingUp,
  Users,
  X,
} from "lucide-react";
import { cn } from "@/lib/utils";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { NotificationsProvider, useNotifications } from "@/components/NotificationsProvider";

export interface NavSubItem {
  label: string;
  href: string;
}

export interface NavItem {
  label: string;
  href: string;
  icon: React.ComponentType<{ className?: string }>;
  badge?: string;
  disabled?: boolean;
  subItems?: NavSubItem[];
}

export interface NavCategory {
  title: string;
  items: NavItem[];
}

export const NAV_CATEGORIES: NavCategory[] = [
  {
    title: "Workspace",
    items: [
      {
        label: "Studio Overview",
        href: "/",
        icon: LayoutDashboard,
      },
    ],
  },
  {
    title: "Avatars & Feeds",
    items: [
      {
        label: "Avatar Studio",
        href: "/creators",
        icon: Users,
        subItems: [
          { label: "All Avatars", href: "/creators" },
          { label: "New Avatar", href: "/creators?new=1" },
        ],
      },
      {
        label: "Trend Connectors",
        href: "/connectors",
        icon: Rss,
        subItems: [
          { label: "Feed Sources", href: "/connectors#sources" },
          { label: "Scraped & Scored", href: "/connectors#scraped" },
        ],
      },
      {
        label: "Creator Analysis",
        href: "/outliers",
        icon: TrendingUp,
        subItems: [
          { label: "Grouped View", href: "/outliers#grouped" },
          { label: "Creator View", href: "/outliers#creator" },
          { label: "Video Breakdown", href: "/outliers#video" },
        ],
      },
    ],
  },
  {
    title: "Production Pipeline",
    items: [
      {
        label: "Idea Intake",
        href: "/intake",
        icon: Sparkles,
      },
      {
        label: "Gate Dashboard",
        href: "/pipeline",
        icon: Kanban,
        subItems: [
          { label: "Kanban Board", href: "/pipeline?view=kanban" },
          { label: "Tabular View", href: "/pipeline?view=table" },
          { label: "Swipe Triage", href: "/pipeline?view=swipe" },
        ],
      },
      {
        label: "Design Style Lab",
        href: "/styles",
        icon: Palette,
        subItems: [
          { label: "Style Library", href: "/styles" },
          { label: "Import SKILL.md", href: "/styles?tab=import" },
          { label: "Extract from Video", href: "/styles?tab=extract" },
        ],
      },
    ],
  },
  {
    title: "Observability",
    items: [
      {
        label: "Cost Ledger",
        href: "/ledger",
        icon: Coins,
        subItems: [
          { label: "Cost Summary", href: "/ledger#summary" },
          { label: "Invocation Logs", href: "/ledger#logs" },
        ],
      },
    ],
  },
];

interface SidebarNavProps {
  totalCostInr: string;
  userEmail?: string | null;
  signOutAction: () => Promise<void>;
  children: React.ReactNode;
}

export function SidebarNav(props: SidebarNavProps) {
  return (
    <NotificationsProvider>
      <SidebarNavInner {...props} />
    </NotificationsProvider>
  );
}

function SidebarNavInner({ totalCostInr, userEmail, signOutAction, children }: SidebarNavProps) {
  const pathname = usePathname();
  const notifs = useNotifications();
  const [mobileOpen, setMobileOpen] = useState(false);
  const [collapsed, setCollapsed] = useState(false);
  const [hoveredHref, setHoveredHref] = useState<string | null>(null);

  const renderNavContent = (isMobile = false) => {
    const isRail = !isMobile && collapsed;
    return (
      <div className="flex h-full flex-col justify-between py-4">
        <div className="space-y-6">
          <div className="flex items-center justify-between px-4">
            <Link href="/" className="flex items-center gap-2 font-semibold tracking-tight">
              <Clapperboard className="h-5 w-5 shrink-0 text-primary" />
              {!isRail && <span>Director Sahab</span>}
            </Link>
            {isMobile ? (
              <Button variant="ghost" size="sm" onClick={() => setMobileOpen(false)} aria-label="Close menu">
                <X className="h-4 w-4" />
              </Button>
            ) : (
              <Button
                variant="ghost"
                size="sm"
                onClick={() => setCollapsed((v) => !v)}
                aria-label={collapsed ? "Expand sidebar" : "Collapse sidebar"}
                title={collapsed ? "Expand sidebar" : "Collapse sidebar"}
              >
                {collapsed ? <PanelLeftOpen className="h-4 w-4" /> : <PanelLeftClose className="h-4 w-4" />}
              </Button>
            )}
          </div>

          <nav aria-label="Sidebar Navigation" className="space-y-5 px-3">
            {NAV_CATEGORIES.map((category) => (
              <div key={category.title} className="space-y-1">
                {!isRail && (
                  <p className="px-2 text-[11px] font-semibold uppercase tracking-wider text-muted-foreground">
                    {category.title}
                  </p>
                )}
                <ul className="space-y-0.5">
                  {category.items.map((item) => {
                    const Icon = item.icon;
                    const active = pathname === item.href;
                    const hasSub = !!item.subItems?.length;
                    const isHovered = hoveredHref === item.href;

                    return (
                      <li
                        key={item.href}
                        className="relative"
                        onMouseEnter={() => hasSub && setHoveredHref(item.href)}
                        onMouseLeave={() => hasSub && setHoveredHref(null)}
                      >
                        {item.disabled ? (
                          <div className="flex cursor-not-allowed items-center justify-between rounded-md px-2.5 py-2 text-sm text-muted-foreground/60">
                            <span className="flex items-center gap-2.5">
                              <Icon className="h-4 w-4" />
                              <span>{item.label}</span>
                            </span>
                            {item.badge && (
                              <Badge variant="outline" className="px-1.5 py-0 text-[10px]">
                                {item.badge}
                              </Badge>
                            )}
                          </div>
                        ) : (
                          <Link
                            href={item.href}
                            onClick={() => isMobile && setMobileOpen(false)}
                            title={isRail ? item.label : undefined}
                            className={cn(
                              "flex items-center justify-between rounded-md px-2.5 py-2 text-sm font-medium transition-colors",
                              active
                                ? "bg-primary/10 text-primary"
                                : "text-muted-foreground hover:bg-muted hover:text-foreground"
                            )}
                          >
                            <span className="flex items-center gap-2.5">
                              <Icon className="h-4 w-4 shrink-0" />
                              {!isRail && <span>{item.label}</span>}
                            </span>
                            {!isRail && hasSub && <ChevronRight className="h-3.5 w-3.5 opacity-60" />}
                          </Link>
                        )}

                        {hasSub && isHovered && !item.disabled && (
                          <div
                            role="menu"
                            aria-label={`${item.label} submenu`}
                            className={cn(
                              "z-40 min-w-[180px] rounded-lg border border-border bg-card p-1.5 shadow-lg",
                              isMobile
                                ? "mt-1 ml-6"
                                : "absolute left-full top-0 ml-1"
                            )}
                          >
                            {item.subItems!.map((sub) => (
                              <Link
                                key={sub.href}
                                href={sub.href}
                                onClick={() => {
                                  setHoveredHref(null);
                                  if (isMobile) setMobileOpen(false);
                                }}
                                className="block rounded-md px-3 py-1.5 text-xs font-medium text-muted-foreground hover:bg-muted hover:text-foreground"
                              >
                                {sub.label}
                              </Link>
                            ))}
                          </div>
                        )}
                      </li>
                    );
                  })}
                </ul>
              </div>
            ))}
          </nav>
        </div>

        {!isRail && (
          <div className="border-t border-border px-4 pt-3 text-xs text-muted-foreground">
            {userEmail && <p className="truncate font-medium text-foreground">{userEmail}</p>}
            <p className="mt-0.5">Theme: System (Auto)</p>
          </div>
        )}
      </div>
    );
  };

  return (
    <div className="flex min-h-screen bg-background">
      {/* Desktop Sidebar */}
      <aside className={cn("relative z-40 hidden shrink-0 border-r border-border bg-card transition-all md:sticky md:top-0 md:block md:h-screen md:overflow-visible", collapsed ? "w-16" : "w-64")}>
        {renderNavContent(false)}
      </aside>

      {/* Mobile Drawer */}
      {mobileOpen && (
        <div className="fixed inset-0 z-50 flex md:hidden">
          <div className="fixed inset-0 bg-black/50" onClick={() => setMobileOpen(false)} />
          <aside className="relative z-10 w-64 border-r border-border bg-card">
            {renderNavContent(true)}
          </aside>
        </div>
      )}

      {/* Main Content Area */}
      <div className="flex min-w-0 flex-1 flex-col">
        <header className="sticky top-0 z-30 flex h-14 items-center justify-between border-b border-border bg-background/85 px-4 backdrop-blur">
          <div className="flex items-center gap-2">
            <Button
              variant="ghost"
              size="sm"
              className="md:hidden"
              onClick={() => setMobileOpen(true)}
              aria-label="Open navigation drawer"
            >
              <Menu className="h-5 w-5" />
            </Button>
            <span className="text-sm font-medium text-muted-foreground md:hidden">Director Sahab</span>
          </div>

          <div className="flex items-center gap-3">
            <Button
              variant="ghost"
              size="sm"
              className="relative"
              aria-label="Open notifications"
              onClick={() => {
                notifs?.setDrawerOpen(true);
                notifs?.markAllRead();
              }}
            >
              <Bell className="h-4 w-4" />
              {(notifs?.unreadCount ?? 0) > 0 && (
                <span className="absolute -right-0.5 -top-0.5 flex h-4 min-w-[16px] items-center justify-center rounded-full bg-primary px-1 text-[10px] font-bold text-primary-foreground">
                  {notifs?.unreadCount}
                </span>
              )}
            </Button>
            <Link href="/ledger">
              <Badge variant="secondary" className="gap-1 px-3 py-1 font-mono text-xs">
                <span>₹{Number(totalCostInr || 0).toFixed(2)}</span>
              </Badge>
            </Link>
            <form action={signOutAction}>
              <Button variant="outline" size="sm" type="submit">
                Sign out
              </Button>
            </form>
          </div>
        </header>

        <main className="mx-auto w-full flex-1 px-4 py-8">{children}</main>
      </div>
    </div>
  );
}
