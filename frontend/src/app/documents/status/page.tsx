"use client";

import React, { useEffect, useState } from "react";
import { RefreshCw } from "lucide-react";
import AppShell from "@/components/AppShell";
import { apiFetch } from "@/lib/api";

interface JobItem {
  id: number;
  document_id: number;
  document_name: string;
  version_id: number;
  version_label: string;
  status: string;
  attempts: number;
  max_retries: number;
  error_message?: string | null;
  created_at: string;
}

export default function IndexingStatusPage() {
  const [jobs, setJobs] = useState<JobItem[]>([]);

  const loadJobs = () => {
    apiFetch<JobItem[]>("/api/documents/jobs/list").then(setJobs).catch(() => {});
  };

  useEffect(() => {
    loadJobs();
    const timer = setInterval(loadJobs, 4000);
    return () => clearInterval(timer);
  }, []);

  const retryJob = async (jobId: number) => {
    await apiFetch(`/api/documents/jobs/${jobId}/retry`, { method: "POST" });
    loadJobs();
  };

  return (
    <AppShell>
      <div className="mx-auto max-w-6xl space-y-5">
        <div className="flex items-center justify-between">
          <div>
            <h1 className="text-xl font-bold text-slate-900">Document Processing & Indexing Queue</h1>
            <p className="text-xs text-slate-500">
              SQLite-backed persistent background worker status (auto-refreshes every 4s).
            </p>
          </div>
          <button
            onClick={loadJobs}
            className="inline-flex items-center gap-1.5 rounded-lg border border-slate-200 bg-white px-3 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50"
          >
            <RefreshCw className="h-3.5 w-3.5" /> Refresh
          </button>
        </div>

        <div className="overflow-hidden rounded-xl border border-slate-200 bg-white shadow-sm">
          <table className="w-full text-left text-sm">
            <thead className="border-b border-slate-200 bg-slate-50 text-xs text-slate-600">
              <tr>
                <th className="px-4 py-3 font-semibold">Job</th>
                <th className="px-4 py-3 font-semibold">Document</th>
                <th className="px-4 py-3 font-semibold">Version</th>
                <th className="px-4 py-3 font-semibold">Status</th>
                <th className="px-4 py-3 font-semibold">Attempts</th>
                <th className="px-4 py-3 font-semibold">Error</th>
                <th className="px-4 py-3 font-semibold text-right">Action</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {jobs.map((j) => (
                <tr key={j.id} className="hover:bg-slate-50">
                  <td className="px-4 py-2.5 text-xs text-slate-500">#{j.id}</td>
                  <td className="px-4 py-2.5 text-xs font-semibold text-slate-800">{j.document_name}</td>
                  <td className="px-4 py-2.5 text-xs text-slate-600">v{j.version_label}</td>
                  <td className="px-4 py-2.5">
                    <span
                      className={`inline-flex rounded-full px-2 py-0.5 text-[11px] font-semibold ${
                        j.status === "READY"
                          ? "bg-emerald-50 text-emerald-700"
                          : j.status === "FAILED"
                          ? "bg-red-50 text-red-700"
                          : "bg-amber-50 text-amber-700"
                      }`}
                    >
                      {j.status}
                    </span>
                  </td>
                  <td className="px-4 py-2.5 text-xs text-slate-600">
                    {j.attempts} / {j.max_retries}
                  </td>
                  <td className="max-w-xs truncate px-4 py-2.5 text-xs text-red-600" title={j.error_message || ""}>
                    {j.error_message || "—"}
                  </td>
                  <td className="px-4 py-2.5 text-right">
                    {j.status === "FAILED" && (
                      <button
                        onClick={() => retryJob(j.id)}
                        className="rounded-lg bg-blue-600 px-2.5 py-1 text-xs font-semibold text-white hover:bg-blue-700"
                      >
                        Retry
                      </button>
                    )}
                  </td>
                </tr>
              ))}
              {jobs.length === 0 && (
                <tr>
                  <td colSpan={7} className="px-4 py-8 text-center text-xs text-slate-500">
                    No indexing jobs recorded.
                  </td>
                </tr>
              )}
            </tbody>
          </table>
        </div>
      </div>
    </AppShell>
  );
}
