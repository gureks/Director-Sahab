"use client";

import { createContext, useContext, useEffect, useState } from "react";
import Link from "next/link";
import { Bell, CheckCircle2, Info, AlertCircle, X } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";

export interface NotificationItem {
  id: string;
  level: "info" | "success" | "error";
  title: string;
  message: string;
  job_id?: string | null;
  stage?: string | null;
  timestamp: string;
}

interface NotificationsCtx {
  notifications: NotificationItem[];
  unreadCount: number;
  drawerOpen: boolean;
  setDrawerOpen: (v: boolean) => void;
  pushNotification: (n: Omit<NotificationItem, "id" | "timestamp">) => void;
  clearUnread: () => void;
}

const Context = createContext<NotificationsCtx | null>(null);

export function useNotifications() {
  return useContext(Context);
}

export function NotificationsProvider({ children }: { children: React.ReactNode }) {
  const [notifications, setNotifications] = useState<NotificationItem[]>([]);
  const [toasts, setToasts] = useState<NotificationItem[]>([]);
  const [unreadCount, setUnreadCount] = useState(0);
  const [drawerOpen, setDrawerOpen] = useState(false);

  const pushNotification = (n: Omit<NotificationItem, "id" | "timestamp">) => {
    const item: NotificationItem = {
      ...n,
      id: `${Date.now()}-${Math.random().toString(36).slice(2, 7)}`,
      timestamp: new Date().toISOString(),
    };
    setNotifications((prev) => [item, ...prev].slice(0, 50));
    setUnreadCount((c) => c + 1);
    setToasts((prev) => [item, ...prev].slice(0, 3));
    setTimeout(() => {
      setToasts((prev) => prev.filter((t) => t.id !== item.id));
    }, 5000);
  };

  useEffect(() => {
    if (typeof window === "undefined" || typeof EventSource === "undefined") return;
    const es = new EventSource("/api/events");
    es.addEventListener("notification", (evt) => {
      try {
        const data = JSON.parse((evt as MessageEvent).data) as NotificationItem;
        setNotifications((prev) => [data, ...prev].slice(0, 50));
        setUnreadCount((c) => c + 1);
        setToasts((prev) => [data, ...prev].slice(0, 3));
        setTimeout(() => {
          setToasts((prev) => prev.filter((t) => t.id !== data.id));
        }, 5000);
      } catch {
        // ignore malformed SSE event
      }
    });
    return () => es.close();
  }, []);

  const clearUnread = () => setUnreadCount(0);

  return (
    <Context.Provider
      value={{ notifications, unreadCount, drawerOpen, setDrawerOpen, pushNotification, clearUnread }}
    >
      {children}

      {/* Realtime Toast Stack */}
      <div className="fixed bottom-4 right-4 z-50 flex w-80 flex-col gap-2 pointer-events-none">
        {toasts.map((t) => (
          <div
            key={t.id}
            role="status"
            className="pointer-events-auto flex items-start gap-2.5 rounded-lg border border-border bg-card p-3 shadow-lg"
          >
            {t.level === "success" ? (
              <CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0 text-emerald-500" />
            ) : t.level === "error" ? (
              <AlertCircle className="mt-0.5 h-4 w-4 shrink-0 text-red-500" />
            ) : (
              <Info className="mt-0.5 h-4 w-4 shrink-0 text-primary" />
            )}
            <div className="min-w-0 flex-1 text-xs">
              <p className="font-semibold">{t.title}</p>
              <p className="text-muted-foreground">{t.message}</p>
              {t.job_id && (
                <Link href={`/jobs/${t.job_id}`} className="mt-1 inline-block text-primary hover:underline">
                  Open Job →
                </Link>
              )}
            </div>
            <button
              type="button"
              onClick={() => setToasts((prev) => prev.filter((x) => x.id !== t.id))}
              className="text-muted-foreground hover:text-foreground"
            >
              <X className="h-3.5 w-3.5" />
            </button>
          </div>
        ))}
      </div>

      {/* Notifications Drawer */}
      {drawerOpen && (
        <div className="fixed inset-0 z-50 flex justify-end">
          <div className="fixed inset-0 bg-black/50" onClick={() => setDrawerOpen(false)} />
          <aside
            role="dialog"
            aria-label="Notifications Drawer"
            className="relative z-10 flex h-full w-full max-w-sm flex-col border-l border-border bg-card p-5 shadow-2xl"
          >
            <div className="flex items-center justify-between border-b border-border pb-3">
              <div className="flex items-center gap-2 font-semibold">
                <Bell className="h-4 w-4 text-primary" />
                <span>Background Activity</span>
              </div>
              <Button variant="ghost" size="sm" onClick={() => setDrawerOpen(false)}>
                <X className="h-4 w-4" />
              </Button>
            </div>
            <div className="mt-4 flex-1 space-y-2 overflow-y-auto">
              {notifications.length === 0 ? (
                <p className="py-8 text-center text-xs text-muted-foreground">
                  No background job updates yet.
                </p>
              ) : (
                notifications.map((n) => (
                  <div key={n.id} className="rounded-lg border border-border p-3 text-xs space-y-1">
                    <div className="flex items-center justify-between">
                      <span className="font-semibold">{n.title}</span>
                      {n.stage && <Badge variant="outline">{n.stage}</Badge>}
                    </div>
                    <p className="text-muted-foreground">{n.message}</p>
                    <div className="flex items-center justify-between pt-1 text-[11px] text-muted-foreground">
                      <span>{new Date(n.timestamp).toLocaleTimeString()}</span>
                      {n.job_id && (
                        <Link
                          href={`/jobs/${n.job_id}`}
                          onClick={() => setDrawerOpen(false)}
                          className="text-primary hover:underline"
                        >
                          View Job →
                        </Link>
                      )}
                    </div>
                  </div>
                ))
              )}
            </div>
          </aside>
        </div>
      )}
    </Context.Provider>
  );
}
