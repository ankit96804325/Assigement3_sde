"use client";

import React, { useState } from "react";
import { useRouter } from "next/navigation";
import { CheckCircle2, FileUp, Loader2 } from "lucide-react";
import AppShell from "@/components/AppShell";
import { API_URL, getStoredToken } from "@/lib/api";

export default function UploadDocumentPage() {
  const router = useRouter();
  const [file, setFile] = useState<File | null>(null);
  const [dragActive, setDragActive] = useState(false);

  const [name, setName] = useState("");
  const [documentType, setDocumentType] = useState("Technical Specifications");
  const [packageName, setPackageName] = useState("ALL");
  const [issueDate, setIssueDate] = useState("");
  const [effectiveDate, setEffectiveDate] = useState("");
  const [versionLabel, setVersionLabel] = useState("1.0");
  const [authorityRank, setAuthorityRank] = useState("1");
  const [description, setDescription] = useState("");

  // Circular fields
  const [targetDocName, setTargetDocName] = useState("");
  const [amendedClause, setAmendedClause] = useState("");
  const [amendEffectiveDate, setAmendEffectiveDate] = useState("");
  const [amendDescription, setAmendDescription] = useState("");

  const [uploading, setUploading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [success, setSuccess] = useState<string | null>(null);

  const handleFile = (f: File) => {
    setFile(f);
    if (!name) setName(f.name);
  };

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!file) {
      setError("Please select a PDF file.");
      return;
    }
    setUploading(true);
    setError(null);
    setSuccess(null);

    try {
      const fd = new FormData();
      fd.append("file", file);
      fd.append("name", name || file.name);
      fd.append("document_type", documentType);
      fd.append("package_name", packageName);
      fd.append("version_label", versionLabel);
      fd.append("authority_rank", authorityRank);
      if (description) fd.append("description", description);
      if (issueDate) fd.append("issue_date", issueDate);
      if (effectiveDate) fd.append("effective_date", effectiveDate);

      if (documentType === "Circular") {
        if (targetDocName) fd.append("target_document_name", targetDocName);
        if (amendedClause) fd.append("amended_clause_number", amendedClause);
        if (amendEffectiveDate) fd.append("amendment_effective_date", amendEffectiveDate);
        if (amendDescription) fd.append("amendment_description", amendDescription);
      }

      const token = getStoredToken();
      const res = await fetch(`${API_URL}/api/documents/upload`, {
        method: "POST",
        headers: token ? { Authorization: `Bearer ${token}` } : {},
        credentials: "include",
        body: fd,
      });

      if (!res.ok) {
        const err = await res.json().catch(() => ({}));
        throw new Error(err.detail || "Upload failed");
      }

      setSuccess("PDF uploaded and queued for background extraction & indexing.");
      setTimeout(() => router.push("/documents/status"), 1200);
    } catch (err: any) {
      setError(err?.message || "Upload failed");
    } finally {
      setUploading(false);
    }
  };

  return (
    <AppShell>
      <div className="mx-auto max-w-3xl space-y-6">
        <div>
          <h1 className="text-xl font-bold text-slate-900">Upload Project PDF</h1>
          <p className="text-xs text-slate-500">
            Uploaded PDFs are queued for background text extraction, OCR, table parsing, and ChromaDB indexing.
          </p>
        </div>

        <form onSubmit={handleSubmit} className="space-y-5 rounded-xl border border-slate-200 bg-white p-6 shadow-sm">
          {/* Drag and drop zone */}
          <div
            onDragOver={(e) => {
              e.preventDefault();
              setDragActive(true);
            }}
            onDragLeave={() => setDragActive(false)}
            onDrop={(e) => {
              e.preventDefault();
              setDragActive(false);
              const f = e.dataTransfer.files?.[0];
              if (f) handleFile(f);
            }}
            className={`flex flex-col items-center justify-center rounded-xl border-2 border-dashed p-8 text-center transition ${
              dragActive ? "border-blue-500 bg-blue-50" : "border-slate-300 bg-slate-50"
            }`}
          >
            <FileUp className="mb-2 h-8 w-8 text-blue-600" />
            <p className="text-sm font-semibold text-slate-700">
              {file ? file.name : "Drag and drop a PDF file here"}
            </p>
            <p className="mt-1 text-xs text-slate-500">or click below to browse</p>
            <input
              type="file"
              accept=".pdf,application/pdf"
              onChange={(e) => {
                const f = e.target.files?.[0];
                if (f) handleFile(f);
              }}
              className="mt-3 text-xs"
            />
          </div>

          <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
            <div>
              <label className="mb-1 block text-xs font-semibold text-slate-700">Document Name *</label>
              <input
                type="text"
                required
                value={name}
                onChange={(e) => setName(e.target.value)}
                className="w-full rounded-lg border border-slate-300 px-3 py-2 text-xs focus:border-blue-500 focus:outline-none"
              />
            </div>

            <div>
              <label className="mb-1 block text-xs font-semibold text-slate-700">Document Type *</label>
              <select
                value={documentType}
                onChange={(e) => setDocumentType(e.target.value)}
                className="w-full rounded-lg border border-slate-300 px-3 py-2 text-xs focus:border-blue-500 focus:outline-none"
              >
                <option value="Contract Conditions">Contract Conditions</option>
                <option value="Technical Specifications">Technical Specifications</option>
                <option value="Quality Manual">Quality Manual</option>
                <option value="Circular">Circular</option>
                <option value="Minutes of Meeting">Minutes of Meeting</option>
                <option value="Other">Other</option>
              </select>
            </div>

            <div>
              <label className="mb-1 block text-xs font-semibold text-slate-700">Package *</label>
              <select
                value={packageName}
                onChange={(e) => setPackageName(e.target.value)}
                className="w-full rounded-lg border border-slate-300 px-3 py-2 text-xs focus:border-blue-500 focus:outline-none"
              >
                <option value="ALL">ALL</option>
                <option value="Package 1">Package 1</option>
                <option value="Package 2">Package 2</option>
                <option value="Package 3">Package 3</option>
              </select>
            </div>

            <div>
              <label className="mb-1 block text-xs font-semibold text-slate-700">Document Version</label>
              <input
                type="text"
                value={versionLabel}
                onChange={(e) => setVersionLabel(e.target.value)}
                className="w-full rounded-lg border border-slate-300 px-3 py-2 text-xs focus:border-blue-500 focus:outline-none"
              />
            </div>

            <div>
              <label className="mb-1 block text-xs font-semibold text-slate-700">Issue Date</label>
              <input
                type="date"
                value={issueDate}
                onChange={(e) => setIssueDate(e.target.value)}
                className="w-full rounded-lg border border-slate-300 px-3 py-2 text-xs focus:border-blue-500 focus:outline-none"
              />
            </div>

            <div>
              <label className="mb-1 block text-xs font-semibold text-slate-700">Effective Date</label>
              <input
                type="date"
                value={effectiveDate}
                onChange={(e) => setEffectiveDate(e.target.value)}
                className="w-full rounded-lg border border-slate-300 px-3 py-2 text-xs focus:border-blue-500 focus:outline-none"
              />
            </div>

            <div>
              <label className="mb-1 block text-xs font-semibold text-slate-700">Authority Rank</label>
              <input
                type="number"
                min={1}
                max={10}
                value={authorityRank}
                onChange={(e) => setAuthorityRank(e.target.value)}
                className="w-full rounded-lg border border-slate-300 px-3 py-2 text-xs focus:border-blue-500 focus:outline-none"
              />
            </div>
          </div>

          <div>
            <label className="mb-1 block text-xs font-semibold text-slate-700">Description</label>
            <textarea
              rows={2}
              value={description}
              onChange={(e) => setDescription(e.target.value)}
              className="w-full rounded-lg border border-slate-300 px-3 py-2 text-xs focus:border-blue-500 focus:outline-none"
            />
          </div>

          {documentType === "Circular" && (
            <div className="space-y-3 rounded-lg border border-blue-200 bg-blue-50/50 p-4">
              <div className="text-xs font-bold text-blue-900">Circular Amendment Details</div>
              <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
                <div>
                  <label className="mb-1 block text-xs font-medium text-slate-700">Original Document Name</label>
                  <input
                    type="text"
                    value={targetDocName}
                    onChange={(e) => setTargetDocName(e.target.value)}
                    placeholder="e.g. Technical_Specifications_Demo.pdf"
                    className="w-full rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-xs"
                  />
                </div>
                <div>
                  <label className="mb-1 block text-xs font-medium text-slate-700">Amended Clause Number *</label>
                  <input
                    type="text"
                    required
                    value={amendedClause}
                    onChange={(e) => setAmendedClause(e.target.value)}
                    placeholder="e.g. 4.12.3"
                    className="w-full rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-xs"
                  />
                </div>
                <div>
                  <label className="mb-1 block text-xs font-medium text-slate-700">Amendment Effective Date</label>
                  <input
                    type="date"
                    value={amendEffectiveDate}
                    onChange={(e) => setAmendEffectiveDate(e.target.value)}
                    className="w-full rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-xs"
                  />
                </div>
                <div>
                  <label className="mb-1 block text-xs font-medium text-slate-700">Amendment Description</label>
                  <input
                    type="text"
                    value={amendDescription}
                    onChange={(e) => setAmendDescription(e.target.value)}
                    placeholder="Summary of modification"
                    className="w-full rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-xs"
                  />
                </div>
              </div>
            </div>
          )}

          {error && (
            <div className="rounded-lg border border-red-200 bg-red-50 px-3 py-2 text-xs text-red-700">
              {error}
            </div>
          )}
          {success && (
            <div className="flex items-center gap-2 rounded-lg border border-emerald-200 bg-emerald-50 px-3 py-2 text-xs text-emerald-700">
              <CheckCircle2 className="h-4 w-4" />
              {success}
            </div>
          )}

          <button
            type="submit"
            disabled={uploading}
            className="inline-flex items-center gap-2 rounded-lg bg-blue-600 px-5 py-2.5 text-xs font-semibold text-white hover:bg-blue-700 disabled:opacity-50"
          >
            {uploading && <Loader2 className="h-4 w-4 animate-spin" />}
            Upload & Queue for Indexing
          </button>
        </form>
      </div>
    </AppShell>
  );
}
