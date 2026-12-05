"use client";

import React, { useEffect, useState } from "react";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import {
  Activity,
  BarChart3,
  BookOpen,
  FileText,
  FolderUp,
  LayoutDashboard,
  LogOut,
  Menu,
  MessageSquare,
  Settings,
  ShieldCheck,
  ThumbsUp,
  Users,
  X,
} from "lucide-react";
import { apiFetch, clearStoredAuth, getStoredToken, getStoredUser, UserInfo } from "@/lib/api";

interface AppShellProps {
  children: React.ReactNode;
}

export default function AppShell({ children }: AppShellProps) {
  const pathname = usePathname();
  const router = useRouter();
  const [user, setUser] = useState<UserInfo | null>(null);
  const [demoMode, setDemoMode] = useState<boolean>(true);
  const [mobileOpen, setMobileOpen] = useState(false);

  useEffect(() => {
    const token = getStoredToken();
    if (!token) {
      router.replace("/login");
      return;
    }
    const cached = getStoredUser();
    if (cached) setUser(cached);

    apiFetch<UserInfo>("/api/auth/me")
      .then((u) => setUser(u))
      .catch(() => {
        clearStoredAuth();
        router.replace("/login");
      });

    apiFetch<{ demo_mode: boolean }>("/api/config/public")
      .then((c) => setDemoMode(c.demo_mode))
      .catch(() => {});
  }, [router]);

  const handleLogout = async () => {
    try {
      await apiFetch("/api/auth/logout", { method: "POST" });
    } catch {
      // ignore
    }
    clearStoredAuth();
    router.push("/login");
  };

  const navItems = [
    { href: "/chat", label: "AI Chatbot", icon: MessageSquare, roles: ["ADMIN", "ENGINEER", "HEAD_OFFICE"] },
    { href: "/dashboard", label: "Dashboard", icon: LayoutDashboard, roles: ["ADMIN", "ENGINEER", "HEAD_OFFICE"] },
    { href: "/documents", label: "Documents", icon: FileText, roles: ["ADMIN", "ENGINEER", "HEAD_OFFICE"] },
    { href: "/documents/upload", label: "PDF Upload", icon: FolderUp, roles: ["ADMIN"] },
    { href: "/documents/status", label: "Indexing Status", icon: Activity, roles: ["ADMIN"] },
    { href: "/viewer", label: "PDF Viewer", icon: BookOpen, roles: ["ADMIN", "ENGINEER", "HEAD_OFFICE"] },
    { href: "/admin/users", label: "Users & Packages", icon: Users, roles: ["ADMIN"] },
    { href: "/admin/feedback", label: "Feedback Analytics", icon: ThumbsUp, roles: ["ADMIN"] },
    { href: "/admin/evaluation", label: "Evaluation", icon: BarChart3, roles: ["ADMIN"] },
    { href: "/settings", label: "Settings", icon: Settings, roles: ["ADMIN"] },
  ];

  const visibleNav = navItems.filter((item) => !user || item.roles.includes(user.role));

  return (
    <div className="flex min-h-screen bg-slate-50 text-slate-900">
      {/* Mobile Sidebar Backdrop */}
      {mobileOpen && (
        <div
          className="fixed inset-0 z-30 bg-slate-900/40 lg:hidden"
          onClick={() => setMobileOpen(false)}
        />
      )}

      {/* Sidebar */}
      <aside
        className={`fixed inset-y-0 left-0 z-40 flex w-64 flex-col border-r border-slate-200 bg-white transition-transform lg:static lg:translate-x-0 ${
          mobileOpen ? "translate-x-0" : "-translate-x-full"
        }`}
      >
        <div className="flex h-16 items-center justify-between border-b border-slate-200 px-5">
          <Link href="/chat" className="flex items-center gap-2.5">
            <div className="flex h-9 w-9 items-center justify-center rounded-lg bg-blue-600 text-white shadow-sm">
              <ShieldCheck className="h-5 w-5" />
            </div>
            <div>
              <div className="text-sm font-bold tracking-tight text-slate-900">RoadDocs AI</div>
              <div className="text-[11px] font-medium text-slate-500">Project Assistant</div>
            </div>
          </Link>
          <button
            onClick={() => setMobileOpen(false)}
            className="rounded-md p-1 text-slate-500 hover:bg-slate-100 lg:hidden"
          >
            <X className="h-5 w-5" />
          </button>
        </div>

        <nav className="flex-1 space-y-1 overflow-y-auto px-3 py-4">
          {visibleNav.map((item) => {
            const Icon = item.icon;
            const active =
              pathname === item.href ||
              (item.href !== "/documents" && pathname.startsWith(item.href + "/"));
            return (
              <Link
                key={item.href}
                href={item.href}
                onClick={() => setMobileOpen(false)}
                className={`flex items-center gap-3 rounded-lg px-3 py-2 text-sm font-medium transition-colors ${
                  active
                    ? "bg-blue-50 text-blue-700"
                    : "text-slate-600 hover:bg-slate-100 hover:text-slate-900"
                }`}
              >
                <Icon className={`h-4 w-4 ${active ? "text-blue-600" : "text-slate-400"}`} />
                {item.label}
              </Link>
            );
          })}
        </nav>

        {/* User Footer */}
        <div className="border-t border-slate-200 p-4">
          {user && (
            <div className="mb-3">
              <div className="truncate text-sm font-semibold text-slate-800">{user.full_name}</div>
              <div className="truncate text-xs text-slate-500">{user.email}</div>
              <div className="mt-1.5 flex flex-wrap gap-1">
                <span className="inline-flex items-center rounded-full bg-blue-50 px-2 py-0.5 text-[11px] font-semibold text-blue-700">
                  {user.role}
                </span>
                {user.role === "ENGINEER" &&
                  user.packages.map((p) => (
                    <span
                      key={p.id}
                      className="inline-flex items-center rounded-full bg-slate-100 px-2 py-0.5 text-[11px] font-medium text-slate-600"
                    >
                      {p.name}
                    </span>
                  ))}
              </div>
            </div>
          )}
          <button
            onClick={handleLogout}
            className="flex w-full items-center justify-center gap-2 rounded-lg border border-slate-200 px-3 py-2 text-xs font-medium text-slate-700 hover:bg-slate-50"
          >
            <LogOut className="h-3.5 w-3.5" />
            Sign Out
          </button>
        </div>
      </aside>

      {/* Main Content */}
      <div className="flex min-w-0 flex-1 flex-col">
        {/* Top Bar with Demo Mode Indicator */}
        <header className="flex h-14 items-center justify-between border-b border-slate-200 bg-white px-4 lg:px-6">
          <div className="flex items-center gap-3">
            <button
              onClick={() => setMobileOpen(true)}
              className="rounded-md p-1.5 text-slate-600 hover:bg-slate-100 lg:hidden"
            >
              <Menu className="h-5 w-5" />
            </button>
            <span className="text-sm font-medium text-slate-600">
              NH-48 Corridor Project Workspace
            </span>
          </div>
          {demoMode && (
            <div className="flex items-center gap-2 rounded-full border border-amber-200 bg-amber-50 px-3 py-1 text-xs font-medium text-amber-800">
              <span className="h-2 w-2 rounded-full bg-amber-500" />
              Demo Mode: Fictional Sample Documents Loaded
            </div>
          )}
        </header>

        <main className="flex-1 p-4 lg:p-6">{children}</main>
      </div>
    </div>
  );
}
