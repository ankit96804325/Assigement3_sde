"use client";

import React, { useEffect, useRef, useState } from "react";
import { ChevronLeft, ChevronRight, FileText, Loader2, ZoomIn, ZoomOut } from "lucide-react";
import { API_URL, getStoredToken } from "@/lib/api";

interface PdfViewerProps {
  documentId: number;
  documentName?: string;
  initialPage?: number;
  highlightBbox?: number[] | null; // [x0, y0, x1, y1] in PDF points
  highlightPassage?: string | null;
}

export default function PdfViewer({
  documentId,
  documentName,
  initialPage = 1,
  highlightBbox = null,
  highlightPassage = null,
}: PdfViewerProps) {
  const canvasRef = useRef<HTMLCanvasElement | null>(null);
  const overlayRef = useRef<HTMLDivElement | null>(null);

  const [pdfDoc, setPdfDoc] = useState<any>(null);
  const [pageNumber, setPageNumber] = useState<number>(initialPage);
  const [numPages, setNumPages] = useState<number>(0);
  const [scale, setScale] = useState<number>(1.2);
  const [loading, setLoading] = useState<boolean>(true);
  const [error, setError] = useState<string | null>(null);
  const [highlightStyle, setHighlightStyle] = useState<React.CSSProperties | null>(null);

  useEffect(() => {
    setPageNumber(initialPage);
  }, [initialPage, documentId]);

  useEffect(() => {
    let cancelled = false;
    async function loadPdf() {
      setLoading(true);
      setError(null);
      try {
        const pdfjsLib = await import("pdfjs-dist");
        pdfjsLib.GlobalWorkerOptions.workerSrc = "/pdf.worker.min.mjs";

        const token = getStoredToken();
        const res = await fetch(`${API_URL}/api/documents/${documentId}/pdf`, {
          headers: token ? { Authorization: `Bearer ${token}` } : {},
          credentials: "include",
        });
        if (!res.ok) {
          throw new Error(`Unable to load PDF (status ${res.status})`);
        }
        const arrayBuffer = await res.arrayBuffer();
        const loadingTask = pdfjsLib.getDocument({ data: arrayBuffer });
        const doc = await loadingTask.promise;
        if (!cancelled) {
          setPdfDoc(doc);
          setNumPages(doc.numPages);
          setLoading(false);
        }
      } catch (err: any) {
        if (!cancelled) {
          setError(err?.message || "Failed to load PDF");
          setLoading(false);
        }
      }
    }
    if (documentId) {
      loadPdf();
    }
    return () => {
      cancelled = true;
    };
  }, [documentId]);

  useEffect(() => {
    let cancelled = false;
    async function renderPage() {
      if (!pdfDoc || !canvasRef.current) return;
      const safePage = Math.max(1, Math.min(pageNumber, pdfDoc.numPages));
      const page = await pdfDoc.getPage(safePage);
      if (cancelled) return;

      const viewport = page.getViewport({ scale });
      const canvas = canvasRef.current;
      const context = canvas.getContext("2d");
      if (!context) return;

      canvas.height = viewport.height;
      canvas.width = viewport.width;

      await page.render({ canvasContext: context, viewport }).promise;
      if (cancelled) return;

      // Compute highlight rectangle if bbox is provided and we are on the cited page
      if (highlightBbox && highlightBbox.length === 4 && safePage === initialPage) {
        const [x0, y0, x1, y1] = highlightBbox;
        setHighlightStyle({
          left: `${x0 * scale}px`,
          top: `${y0 * scale}px`,
          width: `${Math.max(20, (x1 - x0) * scale)}px`,
          height: `${Math.max(16, (y1 - y0) * scale)}px`,
        });
      } else {
        setHighlightStyle(null);
      }
    }
    renderPage();
    return () => {
      cancelled = true;
    };
  }, [pdfDoc, pageNumber, scale, highlightBbox, initialPage]);

  return (
    <div className="flex h-full flex-col overflow-hidden rounded-xl border border-slate-200 bg-white shadow-sm">
      {/* Toolbar */}
      <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-200 bg-slate-50 px-3 py-2">
        <div className="flex min-w-0 items-center gap-2">
          <FileText className="h-4 w-4 shrink-0 text-blue-600" />
          <span className="truncate text-xs font-semibold text-slate-800">
            {documentName || `Document #${documentId}`}
          </span>
        </div>

        <div className="flex items-center gap-1.5">
          <button
            onClick={() => setPageNumber((p) => Math.max(1, p - 1))}
            disabled={pageNumber <= 1}
            className="rounded border border-slate-200 bg-white p-1 text-slate-600 hover:bg-slate-100 disabled:opacity-40"
            title="Previous Page"
          >
            <ChevronLeft className="h-4 w-4" />
          </button>
          <span className="px-1.5 text-xs font-medium text-slate-700">
            Page {pageNumber} / {numPages || "?"}
          </span>
          <button
            onClick={() => setPageNumber((p) => Math.min(numPages || 1, p + 1))}
            disabled={numPages > 0 && pageNumber >= numPages}
            className="rounded border border-slate-200 bg-white p-1 text-slate-600 hover:bg-slate-100 disabled:opacity-40"
            title="Next Page"
          >
            <ChevronRight className="h-4 w-4" />
          </button>

          <div className="mx-1 h-4 w-px bg-slate-200" />

          <button
            onClick={() => setScale((s) => Math.max(0.6, +(s - 0.2).toFixed(1)))}
            className="rounded border border-slate-200 bg-white p-1 text-slate-600 hover:bg-slate-100"
            title="Zoom Out"
          >
            <ZoomOut className="h-4 w-4" />
          </button>
          <span className="w-10 text-center text-xs font-medium text-slate-600">
            {Math.round(scale * 100)}%
          </span>
          <button
            onClick={() => setScale((s) => Math.min(2.4, +(s + 0.2).toFixed(1)))}
            className="rounded border border-slate-200 bg-white p-1 text-slate-600 hover:bg-slate-100"
            title="Zoom In"
          >
            <ZoomIn className="h-4 w-4" />
          </button>
        </div>
      </div>

      {/* Cited Passage Banner */}
      {highlightPassage && (
        <div className="border-b border-amber-200 bg-amber-50 px-3 py-2 text-xs text-amber-900">
          <span className="font-semibold">Highlighted Passage (Page {initialPage}): </span>
          <span className="line-clamp-2">{highlightPassage}</span>
        </div>
      )}

      {/* Canvas Container */}
      <div className="relative flex-1 overflow-auto bg-slate-200/70 p-4">
        {loading && (
          <div className="flex h-64 items-center justify-center gap-2 text-sm text-slate-600">
            <Loader2 className="h-5 w-5 animate-spin text-blue-600" />
            Loading PDF...
          </div>
        )}
        {error && (
          <div className="rounded-lg border border-red-200 bg-red-50 p-4 text-sm text-red-700">
            {error}
          </div>
        )}
        {!loading && !error && (
          <div className="relative mx-auto inline-block bg-white shadow-md">
            <canvas ref={canvasRef} className="block" />
            {highlightStyle && (
              <div
                ref={overlayRef}
                style={highlightStyle}
                className="pointer-events-none absolute rounded border-2 border-amber-500 bg-amber-300/35 transition-all"
              />
            )}
          </div>
        )}
      </div>
    </div>
  );
}
