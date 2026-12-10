"use client";

import { createContext, useContext, useEffect, useState } from "react";
import Link from "next/link";
import { Bell, CheckCircle2, Info, AlertCircle, Trash2, X } from "lucide-react";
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
  read?: boolean;
}

interface NotificationsCtx {
  notifications: NotificationItem[];
  unreadCount: number;
  drawerOpen: boolean;
  setDrawerOpen: (v: boolean) => void;
  pushNotification: (n: Omit<NotificationItem, "id" | "timestamp" | "read">) => void;
  markAllRead: () => void;
  clearAll: () => void;
}

const STORAGE_KEY = "dss_notifications_v1";
const Context = createContext<NotificationsCtx | null>(null);

export function useNotifications() {
  return useContext(Context);
}

export function NotificationsProvider({ children }: { children: React.ReactNode }) {
  const [notifications, setNotifications] = useState<NotificationItem[]>(() => {
    if (typeof window === "undefined") return [];
    try {
      const saved = localStorage.getItem(STORAGE_KEY);
      return saved ? (JSON.parse(saved) as NotificationItem[]) : [];
    } catch {
      return [];
    }
  });
  const [toasts, setToasts] = useState<NotificationItem[]>([]);
  const [drawerOpen, setDrawerOpen] = useState(false);

  useEffect(() => {
    if (typeof window === "undefined") return;
    try {
      localStorage.setItem(STORAGE_KEY, JSON.stringify(notifications.slice(0, 50)));
    } catch {
      // ignore storage quota errors
    }
  }, [notifications]);

  const addItem = (item: NotificationItem) => {
    setNotifications((prev) => [item, ...prev].slice(0, 50));
    setToasts((prev) => [item, ...prev].slice(0, 3));
    setTimeout(() => {
      setToasts((prev) => prev.filter((t) => t.id !== item.id));
    }, 5000);
  };

  const pushNotification = (n: Omit<NotificationItem, "id" | "timestamp" | "read">) => {
    addItem({
      ...n,
      id: `${Date.now()}-${Math.random().toString(36).slice(2, 7)}`,
      timestamp: new Date().toISOString(),
      read: false,
    });
  };

  useEffect(() => {
    if (typeof window === "undefined" || typeof EventSource === "undefined") return;
    const es = new EventSource("/api/events");
    es.addEventListener("notification", (evt) => {
      try {
        const data = JSON.parse((evt as MessageEvent).data) as NotificationItem;
        addItem({ ...data, read: false });
      } catch {
        // ignore malformed SSE event
      }
    });
    return () => es.close();
  }, []);

  const unreadCount = notifications.filter((n) => !n.read).length;

  const markAllRead = () => {
    setNotifications((prev) => prev.map((n) => ({ ...n, read: true })));
  };

  const clearAll = () => {
    setNotifications([]);
  };

  return (
    <Context.Provider
      value={{ notifications, unreadCount, drawerOpen, setDrawerOpen, pushNotification, markAllRead, clearAll }}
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

      {/* Persistent Notifications Drawer */}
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
                <span>Background Activity ({notifications.length})</span>
              </div>
              <div className="flex items-center gap-1">
                {notifications.length > 0 && (
                  <Button variant="ghost" size="sm" onClick={clearAll} title="Clear all notifications">
                    <Trash2 className="h-3.5 w-3.5 mr-1" />
                    Clear
                  </Button>
                )}
                <Button variant="ghost" size="sm" onClick={() => setDrawerOpen(false)} aria-label="Close notifications">
                  <X className="h-4 w-4" />
                </Button>
              </div>
            </div>
            <div className="mt-4 flex-1 space-y-2 overflow-y-auto">
              {notifications.length === 0 ? (
                <p className="py-8 text-center text-xs text-muted-foreground">
                  No background job updates yet.
                </p>
              ) : (
                notifications.map((n) => (
                  <div
                    key={n.id}
                    className={`rounded-lg border border-border p-3 text-xs space-y-1 ${
                      n.read ? "opacity-75" : "border-l-4 border-l-primary bg-primary/5"
                    }`}
                  >
                    <div className="flex items-center justify-between gap-2">
                      <span className="font-semibold flex items-center gap-1.5">
                        {!n.read && <span className="h-2 w-2 rounded-full bg-primary" />}
                        {n.title}
                      </span>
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
