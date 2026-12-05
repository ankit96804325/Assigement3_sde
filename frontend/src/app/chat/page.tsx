"use client";

import React, { useEffect, useRef, useState } from "react";
import {
  Calendar,
  Check,
  Copy,
  FileText,
  Loader2,
  MessageSquarePlus,
  Send,
  ThumbsDown,
  ThumbsUp,
  Trash2,
  X,
} from "lucide-react";
import AppShell from "@/components/AppShell";
import PdfViewer from "@/components/PdfViewer";
import {
  apiFetch,
  ChatMessage,
  Citation,
  Conversation,
  streamChatRequest,
} from "@/lib/api";

const SUGGESTED_QUESTIONS = [
  "What is the latest testing frequency for the GSB layer under Clause 4.12.3?",
  "What does Clause 13.3 say about Interim Payment Certificates?",
  "What is the testing frequency for DBM in the Technical Specifications table?",
  "What is the maximum allowable rut depth during subgrade proof rolling?",
];

export default function ChatPage() {
  const [conversations, setConversations] = useState<Conversation[]>([]);
  const [activeConvId, setActiveConvId] = useState<number | null>(null);
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [input, setInput] = useState("");
  const [sending, setSending] = useState(false);
  const [error, setError] = useState<string | null>(null);

  // Variant & As-On Date controls
  const [variant, setVariant] = useState<string>("A");
  const [asOnDate, setAsOnDate] = useState<string>("");

  // Active Citation for PDF.js Split Pane
  const [selectedCitation, setSelectedCitation] = useState<Citation | null>(null);

  // Feedback state
  const [copiedId, setCopiedId] = useState<number | null>(null);
  const [feedbackModalMsgId, setFeedbackModalMsgId] = useState<number | null>(null);
  const [feedbackComment, setFeedbackComment] = useState("");

  const bottomRef = useRef<HTMLDivElement | null>(null);

  const loadConversations = async () => {
    try {
      const list = await apiFetch<Conversation[]>("/api/chat/conversations");
      setConversations(list);
    } catch {
      // ignore
    }
  };

  useEffect(() => {
    loadConversations();
    apiFetch<{ assignment_variant: string }>("/api/config/public")
      .then((c) => setVariant(c.assignment_variant || "A"))
      .catch(() => {});
  }, []);

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages]);

  const selectConversation = async (convId: number) => {
    setActiveConvId(convId);
    setError(null);
    try {
      const data = await apiFetch<Conversation>(`/api/chat/conversations/${convId}`);
      setMessages(data.messages || []);
    } catch (err: any) {
      setError(err?.message || "Failed to load conversation");
    }
  };

  const startNewChat = () => {
    setActiveConvId(null);
    setMessages([]);
    setSelectedCitation(null);
    setError(null);
  };

  const deleteConv = async (convId: number, e: React.MouseEvent) => {
    e.stopPropagation();
    try {
      await apiFetch(`/api/chat/conversations/${convId}`, { method: "DELETE" });
      if (activeConvId === convId) startNewChat();
      loadConversations();
    } catch {
      // ignore
    }
  };

  const handleSend = async (questionOverride?: string) => {
    const q = (questionOverride ?? input).trim();
    if (!q || sending) return;

    setInput("");
    setError(null);
    setSending(true);

    const tempUserId = Date.now();
    const tempAsstId = Date.now() + 1;

    setMessages((prev) => [
      ...prev,
      {
        id: tempUserId,
        conversation_id: activeConvId || 0,
        role: "user",
        content: q,
        citations: [],
        created_at: new Date().toISOString(),
      },
      {
        id: tempAsstId,
        conversation_id: activeConvId || 0,
        role: "assistant",
        content: "",
        citations: [],
        created_at: new Date().toISOString(),
      },
    ]);

    await streamChatRequest(
      {
        question: q,
        conversation_id: activeConvId,
        as_on_date: asOnDate || null,
        variant,
      },
      {
        onMetadata: (meta) => {
          setActiveConvId(meta.conversation_id);
          setMessages((prev) =>
            prev.map((m) =>
              m.id === tempAsstId
                ? {
                    ...m,
                    conversation_id: meta.conversation_id,
                    citations: meta.citations,
                    variant_used: meta.variant_used,
                    has_answer: meta.has_answer,
                  }
                : m
            )
          );
          if (meta.citations.length > 0 && !selectedCitation) {
            setSelectedCitation(meta.citations[0]);
          }
        },
        onToken: (tok) => {
          setMessages((prev) =>
            prev.map((m) =>
              m.id === tempAsstId ? { ...m, content: m.content + tok } : m
            )
          );
        },
        onDone: (info) => {
          setMessages((prev) =>
            prev.map((m) =>
              m.id === tempAsstId
                ? { ...m, id: info.message_id, conversation_id: info.conversation_id }
                : m
            )
          );
          setSending(false);
          loadConversations();
        },
        onError: (errMsg) => {
          setError(errMsg);
          setMessages((prev) => prev.filter((m) => m.id !== tempAsstId));
          setSending(false);
        },
      }
    );
  };

  const sendFeedback = async (messageId: number, rating: number, comment?: string) => {
    try {
      await apiFetch("/api/chat/feedback", {
        method: "POST",
        body: JSON.stringify({ message_id: messageId, rating, comment: comment || null }),
      });
      setFeedbackModalMsgId(null);
      setFeedbackComment("");
    } catch {
      // ignore
    }
  };

  const copyAnswer = (msg: ChatMessage) => {
    navigator.clipboard.writeText(msg.content);
    setCopiedId(msg.id);
    setTimeout(() => setCopiedId(null), 1500);
  };

  return (
    <AppShell>
      <div className="flex h-[calc(100vh-6.5rem)] gap-4">
        {/* Conversation History Sidebar */}
        <div className="hidden w-60 shrink-0 flex-col rounded-xl border border-slate-200 bg-white shadow-sm md:flex">
          <div className="border-b border-slate-200 p-3">
            <button
              onClick={startNewChat}
              className="flex w-full items-center justify-center gap-2 rounded-lg bg-blue-600 px-3 py-2 text-xs font-semibold text-white hover:bg-blue-700"
            >
              <MessageSquarePlus className="h-4 w-4" />
              New Chat
            </button>
          </div>
          <div className="flex-1 space-y-1 overflow-y-auto p-2">
            {conversations.map((c) => (
              <div
                key={c.id}
                onClick={() => selectConversation(c.id)}
                className={`group flex cursor-pointer items-center justify-between rounded-lg px-2.5 py-2 text-xs ${
                  activeConvId === c.id
                    ? "bg-blue-50 font-semibold text-blue-700"
                    : "text-slate-700 hover:bg-slate-100"
                }`}
              >
                <span className="truncate">{c.title}</span>
                <button
                  onClick={(e) => deleteConv(c.id, e)}
                  className="hidden rounded p-0.5 text-slate-400 hover:text-red-600 group-hover:block"
                  title="Delete"
                >
                  <Trash2 className="h-3.5 w-3.5" />
                </button>
              </div>
            ))}
            {conversations.length === 0 && (
              <div className="px-2 py-6 text-center text-xs text-slate-400">
                No conversations yet
              </div>
            )}
          </div>
        </div>

        {/* Main Chat Area */}
        <div className="flex min-w-0 flex-1 flex-col rounded-xl border border-slate-200 bg-white shadow-sm">
          {/* Chat Controls Bar (Variant & As-On Date) */}
          <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-200 bg-slate-50 px-4 py-2.5">
            <div className="flex items-center gap-2">
              <span className="text-xs font-semibold text-slate-600">Mode:</span>
              <select
                value={variant}
                onChange={(e) => setVariant(e.target.value)}
                className="rounded-lg border border-slate-300 bg-white px-2.5 py-1 text-xs font-medium text-slate-800 focus:border-blue-500 focus:outline-none"
              >
                <option value="A">Variant A – Exact Clause Retrieval</option>
                <option value="B">Variant B – Table Reasoning</option>
                <option value="C">Variant C – Historical As-On Date</option>
                <option value="D">Variant D – Conflicting Documents</option>
              </select>
            </div>

            <div className="flex items-center gap-2">
              <Calendar className="h-3.5 w-3.5 text-slate-500" />
              <span className="text-xs text-slate-600">As on Date:</span>
              <input
                type="date"
                value={asOnDate}
                onChange={(e) => {
                  setAsOnDate(e.target.value);
                  if (e.target.value) setVariant("C");
                }}
                className="rounded-lg border border-slate-300 bg-white px-2 py-1 text-xs text-slate-800 focus:border-blue-500 focus:outline-none"
              />
              {asOnDate && (
                <button
                  onClick={() => setAsOnDate("")}
                  className="text-xs text-slate-400 hover:text-slate-700"
                  title="Clear Date"
                >
                  <X className="h-3.5 w-3.5" />
                </button>
              )}
            </div>
          </div>

          {/* Messages List */}
          <div className="flex-1 space-y-4 overflow-y-auto p-4">
            {messages.length === 0 && (
              <div className="mx-auto max-w-xl py-10 text-center">
                <h2 className="text-lg font-bold text-slate-900">
                  Ask RoadDocs AI about Project Documents
                </h2>
                <p className="mt-1 text-xs text-slate-500">
                  Answers are strictly grounded in your authorized PDFs with exact page citations and amendment resolution.
                </p>
                <div className="mt-5 grid grid-cols-1 gap-2 sm:grid-cols-2">
                  {SUGGESTED_QUESTIONS.map((sq) => (
                    <button
                      key={sq}
                      onClick={() => handleSend(sq)}
                      className="rounded-xl border border-slate-200 bg-slate-50 p-3 text-left text-xs text-slate-700 transition hover:border-blue-300 hover:bg-blue-50"
                    >
                      {sq}
                    </button>
                  ))}
                </div>
              </div>
            )}

            {messages.map((msg) => (
              <div
                key={msg.id}
                className={`flex ${msg.role === "user" ? "justify-end" : "justify-start"}`}
              >
                <div
                  className={`max-w-[85%] rounded-2xl px-4 py-3 text-sm ${
                    msg.role === "user"
                      ? "bg-blue-600 text-white"
                      : "border border-slate-200 bg-slate-50 text-slate-800"
                  }`}
                >
                  <div className="whitespace-pre-wrap leading-relaxed">
                    {msg.content || (sending ? "Searching authorized documents..." : "")}
                  </div>

                  {/* Citations */}
                  {msg.role === "assistant" && msg.citations && msg.citations.length > 0 && (
                    <div className="mt-3 border-t border-slate-200 pt-2.5">
                      <div className="mb-1.5 text-[11px] font-semibold uppercase tracking-wider text-slate-500">
                        Verified Sources ({msg.citations.length})
                      </div>
                      <div className="flex flex-wrap gap-1.5">
                        {msg.citations.map((cit, idx) => (
                          <button
                            key={`${cit.document_id}-${cit.page_number}-${idx}`}
                            onClick={() => setSelectedCitation(cit)}
                            className={`inline-flex items-center gap-1.5 rounded-lg border px-2.5 py-1 text-xs font-medium transition ${
                              selectedCitation?.document_id === cit.document_id &&
                              selectedCitation?.page_number === cit.page_number
                                ? "border-blue-500 bg-blue-50 text-blue-700"
                                : "border-slate-200 bg-white text-slate-700 hover:border-blue-300 hover:bg-blue-50"
                            }`}
                          >
                            <FileText className="h-3.5 w-3.5 text-blue-600" />
                            <span>
                              {cit.document_name} – Page {cit.page_number}
                            </span>
                            {cit.is_amendment && (
                              <span className="rounded bg-emerald-100 px-1 py-0.5 text-[10px] font-semibold text-emerald-800">
                                Circular
                              </span>
                            )}
                            {cit.is_superseded && (
                              <span className="rounded bg-amber-100 px-1 py-0.5 text-[10px] font-semibold text-amber-800">
                                Superseded
                              </span>
                            )}
                          </button>
                        ))}
                      </div>
                    </div>
                  )}

                  {/* Assistant Actions */}
                  {msg.role === "assistant" && msg.content && (
                    <div className="mt-2 flex items-center gap-2 text-slate-400">
                      <button
                        onClick={() => copyAnswer(msg)}
                        className="rounded p-1 hover:bg-slate-200 hover:text-slate-700"
                        title="Copy answer"
                      >
                        {copiedId === msg.id ? (
                          <Check className="h-3.5 w-3.5 text-emerald-600" />
                        ) : (
                          <Copy className="h-3.5 w-3.5" />
                        )}
                      </button>
                      <button
                        onClick={() => sendFeedback(msg.id, 1)}
                        className="rounded p-1 hover:bg-slate-200 hover:text-emerald-600"
                        title="Thumbs up"
                      >
                        <ThumbsUp className="h-3.5 w-3.5" />
                      </button>
                      <button
                        onClick={() => setFeedbackModalMsgId(msg.id)}
                        className="rounded p-1 hover:bg-slate-200 hover:text-red-600"
                        title="Thumbs down / comment"
                      >
                        <ThumbsDown className="h-3.5 w-3.5" />
                      </button>
                    </div>
                  )}
                </div>
              </div>
            ))}
            <div ref={bottomRef} />
          </div>

          {error && (
            <div className="mx-4 mb-2 rounded-lg border border-red-200 bg-red-50 px-3 py-2 text-xs text-red-700">
              {error}
            </div>
          )}

          {/* Input Form */}
          <form
            onSubmit={(e) => {
              e.preventDefault();
              handleSend();
            }}
            className="flex items-center gap-2 border-t border-slate-200 p-3"
          >
            <input
              type="text"
              value={input}
              onChange={(e) => setInput(e.target.value)}
              placeholder="Ask about clauses, testing frequencies, circulars, or tables..."
              className="flex-1 rounded-xl border border-slate-300 px-3.5 py-2.5 text-sm focus:border-blue-500 focus:outline-none focus:ring-2 focus:ring-blue-500/20"
            />
            <button
              type="submit"
              disabled={sending || !input.trim()}
              className="inline-flex items-center gap-1.5 rounded-xl bg-blue-600 px-4 py-2.5 text-sm font-semibold text-white hover:bg-blue-700 disabled:opacity-50"
            >
              {sending ? <Loader2 className="h-4 w-4 animate-spin" /> : <Send className="h-4 w-4" />}
              Send
            </button>
          </form>
        </div>

        {/* Split-Pane PDF.js Viewer */}
        {selectedCitation && (
          <div className="hidden w-[42%] shrink-0 lg:block">
            <div className="mb-1 flex justify-end">
              <button
                onClick={() => setSelectedCitation(null)}
                className="inline-flex items-center gap-1 rounded-md px-2 py-0.5 text-xs text-slate-500 hover:bg-slate-200"
              >
                <X className="h-3.5 w-3.5" /> Close PDF
              </button>
            </div>
            <div className="h-[calc(100%-1.75rem)]">
              <PdfViewer
                documentId={selectedCitation.document_id}
                documentName={selectedCitation.document_name}
                initialPage={selectedCitation.page_number}
                highlightBbox={selectedCitation.bbox}
                highlightPassage={selectedCitation.passage}
              />
            </div>
          </div>
        )}
      </div>

      {/* Feedback Comment Modal */}
      {feedbackModalMsgId !== null && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/40 p-4">
          <div className="w-full max-w-md rounded-xl bg-white p-5 shadow-lg">
            <h3 className="text-sm font-bold text-slate-900">Report Issue / Feedback</h3>
            <p className="mt-1 text-xs text-slate-500">
              Let the Admin know why this answer was not helpful.
            </p>
            <textarea
              rows={3}
              value={feedbackComment}
              onChange={(e) => setFeedbackComment(e.target.value)}
              placeholder="Optional comment..."
              className="mt-3 w-full rounded-lg border border-slate-300 p-2.5 text-xs focus:border-blue-500 focus:outline-none"
            />
            <div className="mt-4 flex justify-end gap-2">
              <button
                onClick={() => setFeedbackModalMsgId(null)}
                className="rounded-lg border border-slate-200 px-3 py-1.5 text-xs font-medium text-slate-600 hover:bg-slate-50"
              >
                Cancel
              </button>
              <button
                onClick={() => sendFeedback(feedbackModalMsgId, -1, feedbackComment)}
                className="rounded-lg bg-red-600 px-3 py-1.5 text-xs font-semibold text-white hover:bg-red-700"
              >
                Submit Negative Feedback
              </button>
            </div>
          </div>
        </div>
      )}
    </AppShell>
  );
}
