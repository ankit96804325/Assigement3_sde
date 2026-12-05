"use client";

import React, { useEffect, useState } from "react";
import Link from "next/link";
import {
  Activity,
  ArrowRight,
  CheckCircle2,
  FileText,
  FolderUp,
  MessageSquare,
  Shield,
} from "lucide-react";
import AppShell from "@/components/AppShell";
import { apiFetch, DocumentItem, getStoredUser, UserInfo } from "@/lib/api";

export default function DashboardPage() {
  const [user, setUser] = useState<UserInfo | null>(null);
  const [docs, setDocs] = useState<DocumentItem[]>([]);
  const [health, setHealth] = useState<any>(null);

  useEffect(() => {
    setUser(getStoredUser());
    apiFetch<DocumentItem[]>("/api/documents").then(setDocs).catch(() => {});
    apiFetch("/health").then(setHealth).catch(() => {});
  }, []);

  const readyCount = docs.filter((d) => d.latest_version?.status === "READY").length;
  const queuedCount = docs.filter((d) =>
    ["QUEUED", "PROCESSING"].includes(d.latest_version?.status || "")
  ).length;
  const failedCount = docs.filter((d) => d.latest_version?.status === "FAILED").length;

  return (
    <AppShell>
      <div className="mx-auto max-w-6xl space-y-6">
        <div className="flex flex-wrap items-center justify-between gap-4">
          <div>
            <h1 className="text-2xl font-bold text-slate-900">
              Welcome back{user ? `, ${user.full_name}` : ""}
            </h1>
            <p className="text-sm text-slate-500">
              Overview of authorized project documents, indexing status, and AI assistant.
            </p>
          </div>
          <div className="flex gap-2">
            <Link
              href="/chat"
              className="inline-flex items-center gap-2 rounded-lg bg-blue-600 px-4 py-2 text-sm font-semibold text-white hover:bg-blue-700"
            >
              <MessageSquare className="h-4 w-4" />
              Open AI Chatbot
            </Link>
            {user?.role === "ADMIN" && (
              <Link
                href="/documents/upload"
                className="inline-flex items-center gap-2 rounded-lg border border-slate-200 bg-white px-4 py-2 text-sm font-semibold text-slate-700 hover:bg-slate-50"
              >
                <FolderUp className="h-4 w-4" />
                Upload PDF
              </Link>
            )}
          </div>
        </div>

        {/* KPI Cards */}
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
          <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
            <div className="flex items-center justify-between text-xs font-medium text-slate-500">
              <span>Authorized Documents</span>
              <FileText className="h-4 w-4 text-blue-600" />
            </div>
            <div className="mt-2 text-2xl font-bold text-slate-900">{docs.length}</div>
            <div className="mt-1 text-xs text-slate-500">{readyCount} indexed & ready</div>
          </div>

          <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
            <div className="flex items-center justify-between text-xs font-medium text-slate-500">
              <span>Indexing Queue</span>
              <Activity className="h-4 w-4 text-amber-600" />
            </div>
            <div className="mt-2 text-2xl font-bold text-slate-900">{queuedCount}</div>
            <div className="mt-1 text-xs text-slate-500">{failedCount} failed jobs</div>
          </div>

          <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
            <div className="flex items-center justify-between text-xs font-medium text-slate-500">
              <span>Vector Store</span>
              <CheckCircle2 className="h-4 w-4 text-emerald-600" />
            </div>
            <div className="mt-2 text-2xl font-bold text-slate-900">
              {health?.services?.chromadb_chunks ?? "—"}
            </div>
            <div className="mt-1 text-xs text-slate-500">ChromaDB persisted chunks</div>
          </div>

          <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
            <div className="flex items-center justify-between text-xs font-medium text-slate-500">
              <span>Access Scope</span>
              <Shield className="h-4 w-4 text-indigo-600" />
            </div>
            <div className="mt-2 text-lg font-bold text-slate-900">{user?.role || "—"}</div>
            <div className="mt-1 truncate text-xs text-slate-500">
              {user?.role === "ENGINEER"
                ? user.packages.map((p) => p.name).join(", ") + " + ALL"
                : "All Project Packages"}
            </div>
          </div>
        </div>

        {/* Recent Authorized Documents */}
        <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
          <div className="mb-4 flex items-center justify-between">
            <h2 className="text-base font-semibold text-slate-900">Recent Authorized Documents</h2>
            <Link
              href="/documents"
              className="inline-flex items-center gap-1 text-xs font-semibold text-blue-600 hover:text-blue-700"
            >
              View all <ArrowRight className="h-3.5 w-3.5" />
            </Link>
          </div>
          <div className="overflow-x-auto">
            <table className="w-full text-left text-sm">
              <thead>
                <tr className="border-b border-slate-200 text-xs text-slate-500">
                  <th className="pb-2 font-semibold">Document Name</th>
                  <th className="pb-2 font-semibold">Type</th>
                  <th className="pb-2 font-semibold">Package</th>
                  <th className="pb-2 font-semibold">Status</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {docs.slice(0, 6).map((d) => {
                  const st = d.latest_version?.status || "UNKNOWN";
                  return (
                    <tr key={d.id} className="hover:bg-slate-50">
                      <td className="py-2.5 font-medium text-slate-800">
                        <Link href={`/documents/${d.id}`} className="hover:text-blue-600">
                          {d.name}
                        </Link>
                      </td>
                      <td className="py-2.5 text-xs text-slate-600">{d.document_type}</td>
                      <td className="py-2.5 text-xs text-slate-600">{d.package_name}</td>
                      <td className="py-2.5">
                        <span
                          className={`inline-flex rounded-full px-2 py-0.5 text-[11px] font-semibold ${
                            st === "READY"
                              ? "bg-emerald-50 text-emerald-700"
                              : st === "FAILED"
                              ? "bg-red-50 text-red-700"
                              : "bg-amber-50 text-amber-700"
                          }`}
                        >
                          {st}
                        </span>
                      </td>
                    </tr>
                  );
                })}
                {docs.length === 0 && (
                  <tr>
                    <td colSpan={4} className="py-6 text-center text-xs text-slate-500">
                      No documents available yet.
                    </td>
                  </tr>
                )}
              </tbody>
            </table>
          </div>
        </div>
      </div>
    </AppShell>
  );
}
