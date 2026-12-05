"use client";

import React, { useEffect, useState } from "react";
import { Loader2, Play } from "lucide-react";
import AppShell from "@/components/AppShell";
import { apiFetch } from "@/lib/api";

export default function AdminEvaluationPage() {
  const [report, setReport] = useState<any>(null);
  const [running, setRunning] = useState(false);

  const loadReport = () => {
    apiFetch("/api/admin/evaluation").then(setReport).catch(() => {});
  };

  useEffect(() => {
    loadReport();
  }, []);

  const runEval = async () => {
    setRunning(true);
    try {
      const res = await apiFetch("/api/admin/evaluation/run?mode=deterministic", {
        method: "POST",
      });
      setReport(res);
    } finally {
      setRunning(false);
    }
  };

  return (
    <AppShell>
      <div className="mx-auto max-w-6xl space-y-6">
        <div className="flex flex-wrap items-center justify-between gap-4">
          <div>
            <h1 className="text-xl font-bold text-slate-900">RAG Evaluation Dashboard</h1>
            <p className="text-xs text-slate-500">
              Measures Retrieval Recall@5 and Citation Success across 26 benchmark questions.
            </p>
          </div>
          <button
            onClick={runEval}
            disabled={running}
            className="inline-flex items-center gap-2 rounded-lg bg-blue-600 px-4 py-2 text-xs font-semibold text-white hover:bg-blue-700 disabled:opacity-50"
          >
            {running ? <Loader2 className="h-4 w-4 animate-spin" /> : <Play className="h-4 w-4" />}
            Run Evaluation
          </button>
        </div>

        {report && (
          <div className="grid grid-cols-1 gap-4 sm:grid-cols-4">
            <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
              <div className="text-xs text-slate-500">Questions Evaluated</div>
              <div className="mt-2 text-2xl font-bold">{report.total_questions}</div>
            </div>
            <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
              <div className="text-xs text-slate-500">Retrieval Recall@5</div>
              <div className="mt-2 text-2xl font-bold text-blue-700">
                {report.retrieval_recall_at_5}%
              </div>
            </div>
            <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
              <div className="text-xs text-slate-500">Citation Success Rate</div>
              <div className="mt-2 text-2xl font-bold text-emerald-700">
                {report.citation_success_rate}%
              </div>
            </div>
            <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
              <div className="text-xs text-slate-500">Failed Retrievals</div>
              <div className="mt-2 text-2xl font-bold text-red-700">
                {report.failed_retrievals ?? 0}
              </div>
            </div>
          </div>
        )}

        <div className="overflow-hidden rounded-xl border border-slate-200 bg-white shadow-sm">
          <table className="w-full text-left text-sm">
            <thead className="border-b border-slate-200 bg-slate-50 text-xs text-slate-600">
              <tr>
                <th className="px-4 py-2.5 font-semibold">#</th>
                <th className="px-4 py-2.5 font-semibold">Question</th>
                <th className="px-4 py-2.5 font-semibold">Expected Source</th>
                <th className="px-4 py-2.5 font-semibold">Recall@5</th>
                <th className="px-4 py-2.5 font-semibold">Citation</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {report?.results?.map((r: any) => (
                <tr key={r.id}>
                  <td className="px-4 py-2.5 text-xs text-slate-500">{r.id}</td>
                  <td className="px-4 py-2.5 text-xs font-medium text-slate-800">{r.question}</td>
                  <td className="px-4 py-2.5 text-xs text-slate-600">
                    {r.expected_document} (p.{r.expected_page})
                  </td>
                  <td className="px-4 py-2.5 text-xs">
                    <span
                      className={`rounded-full px-2 py-0.5 text-[11px] font-semibold ${
                        r.retrieval_recall_at_5
                          ? "bg-emerald-50 text-emerald-700"
                          : "bg-red-50 text-red-700"
                      }`}
                    >
                      {r.retrieval_recall_at_5 ? "PASS" : "FAIL"}
                    </span>
                  </td>
                  <td className="px-4 py-2.5 text-xs">
                    <span
                      className={`rounded-full px-2 py-0.5 text-[11px] font-semibold ${
                        r.citation_success
                          ? "bg-emerald-50 text-emerald-700"
                          : "bg-red-50 text-red-700"
                      }`}
                    >
                      {r.citation_success ? "PASS" : "FAIL"}
                    </span>
                  </td>
                </tr>
              ))}
              {(!report?.results || report.results.length === 0) && (
                <tr>
                  <td colSpan={5} className="px-4 py-8 text-center text-xs text-slate-500">
                    Click &quot;Run Evaluation&quot; to generate real retrieval & citation metrics.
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
