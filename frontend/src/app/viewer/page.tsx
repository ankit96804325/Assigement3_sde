"use client";

import React, { useEffect, useState } from "react";
import AppShell from "@/components/AppShell";
import PdfViewer from "@/components/PdfViewer";
import { apiFetch, DocumentItem } from "@/lib/api";

export default function StandaloneViewerPage() {
  const [docs, setDocs] = useState<DocumentItem[]>([]);
  const [selectedId, setSelectedId] = useState<number | null>(null);

  useEffect(() => {
    apiFetch<DocumentItem[]>("/api/documents")
      .then((list) => {
        setDocs(list);
        if (list.length > 0) setSelectedId(list[0].id);
      })
      .catch(() => {});
  }, []);

  const selectedDoc = docs.find((d) => d.id === selectedId);

  return (
    <AppShell>
      <div className="mx-auto flex h-[calc(100vh-6.5rem)] max-w-6xl flex-col gap-4">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <h1 className="text-xl font-bold text-slate-900">PDF Document Viewer</h1>
          <select
            value={selectedId ?? ""}
            onChange={(e) => setSelectedId(Number(e.target.value))}
            className="rounded-lg border border-slate-300 bg-white px-3 py-2 text-xs font-medium"
          >
            {docs.map((d) => (
              <option key={d.id} value={d.id}>
                {d.name} ({d.package_name})
              </option>
            ))}
          </select>
        </div>

        <div className="min-h-0 flex-1">
          {selectedDoc ? (
            <PdfViewer
              documentId={selectedDoc.id}
              documentName={selectedDoc.name}
              initialPage={1}
            />
          ) : (
            <div className="flex h-full items-center justify-center rounded-xl border border-slate-200 bg-white text-sm text-slate-500">
              Select an authorized document to view.
            </div>
          )}
        </div>
      </div>
    </AppShell>
  );
}
