"use client";

import React, { useEffect, useState } from "react";
import Link from "next/link";
import { Eye, FileText, FolderUp, Search } from "lucide-react";
import AppShell from "@/components/AppShell";
import { apiFetch, DocumentItem, getStoredUser, PackageInfo, UserInfo } from "@/lib/api";

export default function DocumentsPage() {
  const [user, setUser] = useState<UserInfo | null>(null);
  const [docs, setDocs] = useState<DocumentItem[]>([]);
  const [packages, setPackages] = useState<PackageInfo[]>([]);
  const [search, setSearch] = useState("");
  const [docType, setDocType] = useState("");
  const [pkgFilter, setPkgFilter] = useState("");
  const [statusFilter, setStatusFilter] = useState("");
  const [loading, setLoading] = useState(true);

  const loadDocs = async () => {
    setLoading(true);
    try {
      const params = new URLSearchParams();
      if (search.trim()) params.set("search", search.trim());
      if (docType) params.set("document_type", docType);
      if (pkgFilter) params.set("package_name", pkgFilter);
      if (statusFilter) params.set("status", statusFilter);
      const data = await apiFetch<DocumentItem[]>(`/api/documents?${params.toString()}`);
      setDocs(data);
    } catch {
      // ignore
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    setUser(getStoredUser());
    apiFetch<PackageInfo[]>("/api/packages").then(setPackages).catch(() => {});
  }, []);

  useEffect(() => {
    loadDocs();
  }, [search, docType, pkgFilter, statusFilter]);

  return (
    <AppShell>
      <div className="mx-auto max-w-6xl space-y-5">
        <div className="flex flex-wrap items-center justify-between gap-4">
          <div>
            <h1 className="text-xl font-bold text-slate-900">Project Documents</h1>
            <p className="text-xs text-slate-500">
              Search, filter, and inspect authorized engineering documents.
            </p>
          </div>
          {user?.role === "ADMIN" && (
            <Link
              href="/documents/upload"
              className="inline-flex items-center gap-2 rounded-lg bg-blue-600 px-4 py-2 text-xs font-semibold text-white hover:bg-blue-700"
            >
              <FolderUp className="h-4 w-4" />
              Upload PDF
            </Link>
          )}
        </div>

        {/* Filters */}
        <div className="grid grid-cols-1 gap-3 rounded-xl border border-slate-200 bg-white p-4 shadow-sm sm:grid-cols-4">
          <div className="relative">
            <Search className="absolute left-3 top-2.5 h-4 w-4 text-slate-400" />
            <input
              type="text"
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              placeholder="Search document name..."
              className="w-full rounded-lg border border-slate-300 py-2 pl-9 pr-3 text-xs focus:border-blue-500 focus:outline-none"
            />
          </div>
          <select
            value={docType}
            onChange={(e) => setDocType(e.target.value)}
            className="rounded-lg border border-slate-300 px-3 py-2 text-xs focus:border-blue-500 focus:outline-none"
          >
            <option value="">All Document Types</option>
            <option value="Contract Conditions">Contract Conditions</option>
            <option value="Technical Specifications">Technical Specifications</option>
            <option value="Quality Manual">Quality Manual</option>
            <option value="Circular">Circular</option>
            <option value="Minutes of Meeting">Minutes of Meeting</option>
            <option value="Other">Other</option>
          </select>
          <select
            value={pkgFilter}
            onChange={(e) => setPkgFilter(e.target.value)}
            className="rounded-lg border border-slate-300 px-3 py-2 text-xs focus:border-blue-500 focus:outline-none"
          >
            <option value="">All Authorized Packages</option>
            {packages.map((p) => (
              <option key={p.id} value={p.name}>
                {p.name}
              </option>
            ))}
          </select>
          <select
            value={statusFilter}
            onChange={(e) => setStatusFilter(e.target.value)}
            className="rounded-lg border border-slate-300 px-3 py-2 text-xs focus:border-blue-500 focus:outline-none"
          >
            <option value="">All Statuses</option>
            <option value="READY">READY</option>
            <option value="QUEUED">QUEUED</option>
            <option value="PROCESSING">PROCESSING</option>
            <option value="FAILED">FAILED</option>
          </select>
        </div>

        {/* Table */}
        <div className="overflow-hidden rounded-xl border border-slate-200 bg-white shadow-sm">
          <div className="overflow-x-auto">
            <table className="w-full text-left text-sm">
              <thead className="border-b border-slate-200 bg-slate-50 text-xs text-slate-600">
                <tr>
                  <th className="px-4 py-3 font-semibold">Document</th>
                  <th className="px-4 py-3 font-semibold">Type</th>
                  <th className="px-4 py-3 font-semibold">Package</th>
                  <th className="px-4 py-3 font-semibold">Effective Date</th>
                  <th className="px-4 py-3 font-semibold">Version</th>
                  <th className="px-4 py-3 font-semibold">Status</th>
                  <th className="px-4 py-3 font-semibold text-right">Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {loading && (
                  <tr>
                    <td colSpan={7} className="px-4 py-8 text-center text-xs text-slate-500">
                      Loading documents...
                    </td>
                  </tr>
                )}
                {!loading &&
                  docs.map((d) => {
                    const st = d.latest_version?.status || "UNKNOWN";
                    return (
                      <tr key={d.id} className="hover:bg-slate-50">
                        <td className="px-4 py-3">
                          <div className="flex items-center gap-2">
                            <FileText className="h-4 w-4 shrink-0 text-blue-600" />
                            <div>
                              <Link
                                href={`/documents/${d.id}`}
                                className="font-semibold text-slate-800 hover:text-blue-600"
                              >
                                {d.name}
                              </Link>
                              {d.is_demo && (
                                <span className="ml-2 rounded bg-amber-100 px-1.5 py-0.5 text-[10px] font-medium text-amber-800">
                                  Demo
                                </span>
                              )}
                            </div>
                          </div>
                        </td>
                        <td className="px-4 py-3 text-xs text-slate-600">{d.document_type}</td>
                        <td className="px-4 py-3 text-xs text-slate-600">{d.package_name}</td>
                        <td className="px-4 py-3 text-xs text-slate-600">
                          {d.effective_date || "—"}
                        </td>
                        <td className="px-4 py-3 text-xs text-slate-600">
                          v{d.active_version?.version_label || d.latest_version?.version_label || "1.0"}
                        </td>
                        <td className="px-4 py-3">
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
                        <td className="px-4 py-3 text-right">
                          <Link
                            href={`/documents/${d.id}`}
                            className="inline-flex items-center gap-1 rounded-lg border border-slate-200 px-2.5 py-1 text-xs font-medium text-slate-700 hover:bg-slate-100"
                          >
                            <Eye className="h-3.5 w-3.5" /> Inspect
                          </Link>
                        </td>
                      </tr>
                    );
                  })}
                {!loading && docs.length === 0 && (
                  <tr>
                    <td colSpan={7} className="px-4 py-8 text-center text-xs text-slate-500">
                      No matching documents found.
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
