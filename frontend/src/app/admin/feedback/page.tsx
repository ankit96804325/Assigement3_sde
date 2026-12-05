"use client";

import React, { useEffect, useState } from "react";
import { AlertCircle, MessageSquare, ThumbsDown, ThumbsUp } from "lucide-react";
import AppShell from "@/components/AppShell";
import { apiFetch } from "@/lib/api";

export default function AdminFeedbackPage() {
  const [stats, setStats] = useState<any>(null);
  const [feedbacks, setFeedbacks] = useState<any[]>([]);

  useEffect(() => {
    apiFetch("/api/admin/dashboard").then(setStats).catch(() => {});
    apiFetch<any[]>("/api/admin/feedback").then(setFeedbacks).catch(() => {});
  }, []);

  return (
    <AppShell>
      <div className="mx-auto max-w-6xl space-y-6">
        <h1 className="text-xl font-bold text-slate-900">Admin Feedback & Analytics Dashboard</h1>

        {stats && (
          <div className="grid grid-cols-1 gap-4 sm:grid-cols-4">
            <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
              <div className="flex items-center justify-between text-xs text-slate-500">
                <span>Total Questions</span>
                <MessageSquare className="h-4 w-4 text-blue-600" />
              </div>
              <div className="mt-2 text-2xl font-bold">{stats.total_questions}</div>
            </div>
            <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
              <div className="flex items-center justify-between text-xs text-slate-500">
                <span>Positive Feedback</span>
                <ThumbsUp className="h-4 w-4 text-emerald-600" />
              </div>
              <div className="mt-2 text-2xl font-bold text-emerald-700">{stats.positive_feedback}</div>
            </div>
            <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
              <div className="flex items-center justify-between text-xs text-slate-500">
                <span>Negative Feedback</span>
                <ThumbsDown className="h-4 w-4 text-red-600" />
              </div>
              <div className="mt-2 text-2xl font-bold text-red-700">{stats.negative_feedback}</div>
            </div>
            <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
              <div className="flex items-center justify-between text-xs text-slate-500">
                <span>Indexing Failures</span>
                <AlertCircle className="h-4 w-4 text-amber-600" />
              </div>
              <div className="mt-2 text-2xl font-bold">{stats.failed_jobs}</div>
            </div>
          </div>
        )}

        <div className="grid grid-cols-1 gap-5 lg:grid-cols-2">
          {/* Most Accessed Docs */}
          <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
            <h2 className="mb-3 text-sm font-bold text-slate-900">Most Cited Documents</h2>
            <div className="space-y-2">
              {stats?.most_accessed_documents?.map((d: any) => (
                <div key={d.name} className="flex items-center justify-between text-xs">
                  <span className="font-medium text-slate-700">{d.name}</span>
                  <span className="rounded bg-blue-50 px-2 py-0.5 font-semibold text-blue-700">
                    {d.citations} citations
                  </span>
                </div>
              ))}
              {(!stats?.most_accessed_documents || stats.most_accessed_documents.length === 0) && (
                <p className="text-xs text-slate-500">No citation telemetry yet.</p>
              )}
            </div>
          </div>

          {/* Recent Conversations */}
          <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
            <h2 className="mb-3 text-sm font-bold text-slate-900">Recent Conversations</h2>
            <div className="space-y-2">
              {stats?.recent_conversations?.map((c: any) => (
                <div key={c.id} className="flex items-center justify-between text-xs">
                  <span className="truncate font-medium text-slate-700">{c.title}</span>
                  <span className="text-slate-400">{c.user_email}</span>
                </div>
              ))}
              {(!stats?.recent_conversations || stats.recent_conversations.length === 0) && (
                <p className="text-xs text-slate-500">No conversations yet.</p>
              )}
            </div>
          </div>
        </div>

        {/* Feedback Records */}
        <div className="overflow-hidden rounded-xl border border-slate-200 bg-white shadow-sm">
          <div className="border-b border-slate-200 px-5 py-3 text-sm font-bold text-slate-900">
            User Feedback Records
          </div>
          <table className="w-full text-left text-sm">
            <thead className="border-b border-slate-200 bg-slate-50 text-xs text-slate-600">
              <tr>
                <th className="px-4 py-2.5 font-semibold">User</th>
                <th className="px-4 py-2.5 font-semibold">Rating</th>
                <th className="px-4 py-2.5 font-semibold">Comment</th>
                <th className="px-4 py-2.5 font-semibold">Answer Preview</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {feedbacks.map((f) => (
                <tr key={f.id}>
                  <td className="px-4 py-2.5 text-xs text-slate-700">{f.user_email}</td>
                  <td className="px-4 py-2.5 text-xs">
                    {f.rating > 0 ? (
                      <span className="rounded-full bg-emerald-50 px-2 py-0.5 font-semibold text-emerald-700">
                        Thumbs Up
                      </span>
                    ) : (
                      <span className="rounded-full bg-red-50 px-2 py-0.5 font-semibold text-red-700">
                        Thumbs Down
                      </span>
                    )}
                  </td>
                  <td className="px-4 py-2.5 text-xs text-slate-600">{f.comment || "—"}</td>
                  <td className="max-w-md truncate px-4 py-2.5 text-xs text-slate-500">
                    {f.answer_preview}
                  </td>
                </tr>
              ))}
              {feedbacks.length === 0 && (
                <tr>
                  <td colSpan={4} className="px-4 py-6 text-center text-xs text-slate-500">
                    No feedback submitted yet.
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
