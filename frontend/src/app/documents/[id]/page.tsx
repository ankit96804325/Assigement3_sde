"use client";

import React, { useEffect, useState } from "react";
import { useParams, useRouter } from "next/navigation";
import { AlertTriangle, RefreshCw, Trash2 } from "lucide-react";
import AppShell from "@/components/AppShell";
import PdfViewer from "@/components/PdfViewer";
import { API_URL, apiFetch, DocumentItem, getStoredToken, getStoredUser, UserInfo } from "@/lib/api";

export default function DocumentDetailsPage() {
  const params = useParams();
  const router = useRouter();
  const docId = Number(params.id);

  const [user, setUser] = useState<UserInfo | null>(null);
  const [doc, setDoc] = useState<DocumentItem | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [replaceFile, setReplaceFile] = useState<File | null>(null);
  const [replaceLabel, setReplaceLabel] = useState("");
  const [replacing, setReplacing] = useState(false);

  const loadDoc = async () => {
    try {
      const data = await apiFetch<DocumentItem>(`/api/documents/${docId}`);
      setDoc(data);
    } catch (err: any) {
      setError(err?.message || "Failed to load document");
    }
  };

  useEffect(() => {
    setUser(getStoredUser());
    if (docId) loadDoc();
  }, [docId]);

  const handleReplace = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!replaceFile) return;
    setReplacing(true);
    try {
      const fd = new FormData();
      fd.append("file", replaceFile);
      if (replaceLabel) fd.append("version_label", replaceLabel);
      const token = getStoredToken();
      const res = await fetch(`${API_URL}/api/documents/${docId}/replace`, {
        method: "POST",
        headers: token ? { Authorization: `Bearer ${token}` } : {},
        credentials: "include",
        body: fd,
      });
      if (!res.ok) throw new Error("Replacement upload failed");
      setReplaceFile(null);
      setReplaceLabel("");
      await loadDoc();
    } catch (err: any) {
      setError(err?.message || "Replacement failed");
    } finally {
      setReplacing(false);
    }
  };

  const handleDeactivate = async () => {
    if (!confirm("Deactivate this document and remove it from active search?")) return;
    await apiFetch(`/api/documents/${docId}`, { method: "DELETE" });
    router.push("/documents");
  };

  return (
    <AppShell>
      <div className="mx-auto max-w-6xl space-y-5">
        {error && (
          <div className="rounded-lg border border-red-200 bg-red-50 p-4 text-sm text-red-700">
            {error}
          </div>
        )}

        {doc && (
          <>
            <div className="flex flex-wrap items-start justify-between gap-4 rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
              <div>
                <h1 className="text-xl font-bold text-slate-900">{doc.name}</h1>
                <div className="mt-1 flex flex-wrap gap-2 text-xs text-slate-500">
                  <span>Type: {doc.document_type}</span>
                  <span>•</span>
                  <span>Package: {doc.package_name}</span>
                  <span>•</span>
                  <span>Effective: {doc.effective_date || "N/A"}</span>
                  <span>•</span>
                  <span>Authority Rank: {doc.authority_rank}</span>
                </div>
                {doc.latest_version?.error_message && (
                  <div className="mt-2 flex items-center gap-1.5 rounded-lg bg-red-50 px-3 py-1.5 text-xs text-red-700">
                    <AlertTriangle className="h-4 w-4 shrink-0" />
                    {doc.latest_version.error_message}
                  </div>
                )}
              </div>

              {user?.role === "ADMIN" && (
                <button
                  onClick={handleDeactivate}
                  className="inline-flex items-center gap-1.5 rounded-lg border border-red-200 bg-red-50 px-3 py-1.5 text-xs font-semibold text-red-700 hover:bg-red-100"
                >
                  <Trash2 className="h-3.5 w-3.5" /> Deactivate
                </button>
              )}
            </div>

            <div className="grid grid-cols-1 gap-5 lg:grid-cols-12">
              <div className="space-y-5 lg:col-span-5">
                {/* Version History */}
                <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
                  <h2 className="mb-3 text-sm font-bold text-slate-900">Version History</h2>
                  <div className="space-y-2">
                    {doc.versions.map((v) => (
                      <div
                        key={v.id}
                        className="flex items-center justify-between rounded-lg border border-slate-200 p-3 text-xs"
                      >
                        <div>
                          <div className="font-semibold text-slate-800">
                            v{v.version_label} ({v.file_name})
                          </div>
                          <div className="text-slate-500">
                            {v.page_count} pages • Status: {v.status}
                          </div>
                        </div>
                        {v.is_active && (
                          <span className="rounded-full bg-emerald-100 px-2 py-0.5 text-[10px] font-semibold text-emerald-800">
                            ACTIVE
                          </span>
                        )}
                      </div>
                    ))}
                  </div>
                </div>

                {/* Replace Document (Admin) */}
                {user?.role === "ADMIN" && (
                  <form
                    onSubmit={handleReplace}
                    className="space-y-3 rounded-xl border border-slate-200 bg-white p-5 shadow-sm"
                  >
                    <h2 className="text-sm font-bold text-slate-900">Upload Corrected Version</h2>
                    <p className="text-xs text-slate-500">
                      The current active version remains searchable until the new version finishes indexing.
                    </p>
                    <input
                      type="file"
                      accept=".pdf"
                      required
                      onChange={(e) => setReplaceFile(e.target.files?.[0] || null)}
                      className="block w-full text-xs"
                    />
                    <input
                      type="text"
                      value={replaceLabel}
                      onChange={(e) => setReplaceLabel(e.target.value)}
                      placeholder="New version label (e.g. 2.0)"
                      className="w-full rounded-lg border border-slate-300 px-3 py-1.5 text-xs"
                    />
                    <button
                      type="submit"
                      disabled={replacing || !replaceFile}
                      className="inline-flex items-center gap-1.5 rounded-lg bg-blue-600 px-4 py-2 text-xs font-semibold text-white hover:bg-blue-700 disabled:opacity-50"
                    >
                      <RefreshCw className="h-3.5 w-3.5" />
                      {replacing ? "Uploading..." : "Replace Document"}
                    </button>
                  </form>
                )}
              </div>

              {/* PDF Preview */}
              <div className="h-[640px] lg:col-span-7">
                <PdfViewer documentId={doc.id} documentName={doc.name} initialPage={1} />
              </div>
            </div>
          </>
        )}
      </div>
    </AppShell>
  );
}
