export const API_URL =
  process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";

export interface PackageInfo {
  id: number;
  name: string;
  description?: string;
  is_global: boolean;
}

export interface UserInfo {
  id: number;
  email: string;
  full_name: string;
  role: "ADMIN" | "ENGINEER" | "HEAD_OFFICE";
  is_active: boolean;
  packages: PackageInfo[];
  created_at: string;
}

export interface Citation {
  document_id: number;
  version_id: number;
  document_name: string;
  document_type: string;
  package_name: string;
  page_number: number;
  clause_number?: string | null;
  clause_heading?: string | null;
  passage: string;
  score: number;
  bbox?: number[] | null;
  page_width?: number | null;
  page_height?: number | null;
  is_amendment: boolean;
  is_superseded: boolean;
  effective_date?: string | null;
}

export interface ChatMessage {
  id: number;
  conversation_id: number;
  role: "user" | "assistant";
  content: string;
  citations: Citation[];
  variant_used?: string | null;
  as_on_date?: string | null;
  has_answer?: boolean | null;
  created_at: string;
}

export interface Conversation {
  id: number;
  title: string;
  as_on_date?: string | null;
  created_at: string;
  updated_at: string;
  messages: ChatMessage[];
}

export interface DocumentVersion {
  id: number;
  document_id: number;
  version_number: number;
  version_label: string;
  file_name: string;
  file_size: number;
  page_count: number;
  status: "QUEUED" | "PROCESSING" | "READY" | "FAILED";
  error_message?: string | null;
  is_active: boolean;
  created_at: string;
  activated_at?: string | null;
}

export interface DocumentItem {
  id: number;
  name: string;
  document_type: string;
  description?: string | null;
  package_id: number;
  package_name: string;
  issue_date?: string | null;
  effective_date?: string | null;
  authority_rank: number;
  is_active: boolean;
  is_demo: boolean;
  created_at: string;
  updated_at: string;
  active_version?: DocumentVersion | null;
  latest_version?: DocumentVersion | null;
  versions: DocumentVersion[];
}

export function getStoredToken(): string | null {
  if (typeof window === "undefined") return null;
  return localStorage.getItem("roaddocs_token");
}

export function setStoredAuth(token: string, user: UserInfo): void {
  localStorage.setItem("roaddocs_token", token);
  localStorage.setItem("roaddocs_user", JSON.stringify(user));
}

export function clearStoredAuth(): void {
  localStorage.removeItem("roaddocs_token");
  localStorage.removeItem("roaddocs_user");
}

export function getStoredUser(): UserInfo | null {
  if (typeof window === "undefined") return null;
  const raw = localStorage.getItem("roaddocs_user");
  if (!raw) return null;
  try {
    return JSON.parse(raw) as UserInfo;
  } catch {
    return null;
  }
}

export async function apiFetch<T = unknown>(
  path: string,
  options: RequestInit = {}
): Promise<T> {
  const token = getStoredToken();
  const headers: Record<string, string> = {
    ...(options.headers as Record<string, string> | undefined),
  };
  if (token) {
    headers["Authorization"] = `Bearer ${token}`;
  }
  if (!(options.body instanceof FormData) && !headers["Content-Type"]) {
    headers["Content-Type"] = "application/json";
  }

  const res = await fetch(`${API_URL}${path}`, {
    ...options,
    headers,
    credentials: "include",
  });

  if (res.status === 401 && typeof window !== "undefined") {
    clearStoredAuth();
    if (!window.location.pathname.startsWith("/login")) {
      window.location.href = "/login";
    }
    throw new Error("Unauthorized");
  }

  if (!res.ok) {
    let msg = `Request failed (${res.status})`;
    try {
      const err = await res.json();
      msg = err.detail || err.message || msg;
    } catch {
      // ignore
    }
    throw new Error(msg);
  }

  return res.json() as Promise<T>;
}

export async function streamChatRequest(
  body: {
    question: string;
    conversation_id?: number | null;
    as_on_date?: string | null;
    variant?: string | null;
  },
  handlers: {
    onMetadata: (meta: {
      conversation_id: number;
      variant_used: string;
      has_answer: boolean;
      citations: Citation[];
    }) => void;
    onToken: (text: string) => void;
    onDone: (info: { message_id: number; conversation_id: number }) => void;
    onError: (err: string) => void;
  }
): Promise<void> {
  const token = getStoredToken();
  const res = await fetch(`${API_URL}/api/chat`, {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      ...(token ? { Authorization: `Bearer ${token}` } : {}),
    },
    credentials: "include",
    body: JSON.stringify({ ...body, stream: true }),
  });

  if (!res.ok) {
    let msg = `Chat error (${res.status})`;
    try {
      const e = await res.json();
      msg = e.detail || msg;
    } catch {
      // ignore
    }
    handlers.onError(msg);
    return;
  }

  const reader = res.body?.getReader();
  if (!reader) {
    handlers.onError("Streaming not supported by browser.");
    return;
  }

  const decoder = new TextDecoder();
  let buffer = "";
  let currentEvent = "message";

  while (true) {
    const { done, value } = await reader.read();
    if (done) break;
    buffer += decoder.decode(value, { stream: true });

    const lines = buffer.split("\n");
    buffer = lines.pop() || "";

    for (const line of lines) {
      const trimmed = line.trim();
      if (trimmed.startsWith("event:")) {
        currentEvent = trimmed.slice(6).trim();
      } else if (trimmed.startsWith("data:")) {
        const dataStr = trimmed.slice(5).trim();
        if (!dataStr) continue;
        try {
          const parsed = JSON.parse(dataStr);
          if (currentEvent === "metadata") {
            handlers.onMetadata(parsed);
          } else if (currentEvent === "token") {
            handlers.onToken(parsed.text || "");
          } else if (currentEvent === "done") {
            handlers.onDone(parsed);
          } else if (currentEvent === "error") {
            handlers.onError(parsed.error || "Unknown streaming error");
          }
        } catch {
          // ignore malformed chunk
        }
      }
    }
  }
}
