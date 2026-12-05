"use client";

import React, { useEffect, useState } from "react";
import { CheckCircle2, Save } from "lucide-react";
import AppShell from "@/components/AppShell";
import { apiFetch } from "@/lib/api";

export default function SettingsPage() {
  const [provider, setProvider] = useState("openai");
  const [model, setModel] = useState("gpt-4o-mini");
  const [apiKey, setApiKey] = useState("");
  const [apiKeySet, setApiKeySet] = useState(false);
  const [baseUrl, setBaseUrl] = useState("https://api.openai.com/v1");
  const [ollamaUrl, setOllamaUrl] = useState("http://localhost:11434");
  const [variant, setVariant] = useState("A");
  const [topK, setTopK] = useState(8);
  const [threshold, setThreshold] = useState(0.2);
  const [saved, setSaved] = useState(false);

  useEffect(() => {
    apiFetch<any>("/api/admin/settings")
      .then((s) => {
        setProvider(s.llm_provider);
        setModel(s.llm_model);
        setApiKeySet(s.llm_api_key_set);
        setBaseUrl(s.llm_base_url);
        setOllamaUrl(s.ollama_base_url);
        setVariant(s.assignment_variant);
        setTopK(s.retrieval_top_k);
        setThreshold(s.retrieval_score_threshold);
      })
      .catch(() => {});
  }, []);

  const handleSave = async (e: React.FormEvent) => {
    e.preventDefault();
    setSaved(false);
    await apiFetch("/api/admin/settings", {
      method: "PUT",
      body: JSON.stringify({
        llm_provider: provider,
        llm_model: model,
        llm_api_key: apiKey || undefined,
        llm_base_url: baseUrl,
        ollama_base_url: ollamaUrl,
        assignment_variant: variant,
        retrieval_top_k: Number(topK),
        retrieval_score_threshold: Number(threshold),
      }),
    });
    setApiKey("");
    setSaved(true);
  };

  return (
    <AppShell>
      <div className="mx-auto max-w-3xl space-y-6">
        <div>
          <h1 className="text-xl font-bold text-slate-900">System & AI Settings</h1>
          <p className="text-xs text-slate-500">
            Configure LLM provider (OpenAI-compatible or Ollama), retrieval thresholds, and Assignment Variant.
          </p>
        </div>

        <form
          onSubmit={handleSave}
          className="space-y-4 rounded-xl border border-slate-200 bg-white p-6 shadow-sm"
        >
          <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
            <div>
              <label className="mb-1 block text-xs font-semibold text-slate-700">LLM Provider</label>
              <select
                value={provider}
                onChange={(e) => setProvider(e.target.value)}
                className="w-full rounded-lg border border-slate-300 px-3 py-2 text-xs"
              >
                <option value="openai">OpenAI-Compatible API</option>
                <option value="ollama">Ollama (Local Model)</option>
                <option value="mock">Deterministic Mock (Testing Only)</option>
              </select>
            </div>

            <div>
              <label className="mb-1 block text-xs font-semibold text-slate-700">Model Name</label>
              <input
                type="text"
                value={model}
                onChange={(e) => setModel(e.target.value)}
                className="w-full rounded-lg border border-slate-300 px-3 py-2 text-xs"
              />
            </div>

            <div>
              <label className="mb-1 block text-xs font-semibold text-slate-700">
                API Key {apiKeySet ? "(Configured)" : "(Not Set)"}
              </label>
              <input
                type="password"
                value={apiKey}
                onChange={(e) => setApiKey(e.target.value)}
                placeholder="Leave blank to keep existing key"
                className="w-full rounded-lg border border-slate-300 px-3 py-2 text-xs"
              />
            </div>

            <div>
              <label className="mb-1 block text-xs font-semibold text-slate-700">OpenAI Base URL</label>
              <input
                type="text"
                value={baseUrl}
                onChange={(e) => setBaseUrl(e.target.value)}
                className="w-full rounded-lg border border-slate-300 px-3 py-2 text-xs"
              />
            </div>

            <div>
              <label className="mb-1 block text-xs font-semibold text-slate-700">Ollama Base URL</label>
              <input
                type="text"
                value={ollamaUrl}
                onChange={(e) => setOllamaUrl(e.target.value)}
                className="w-full rounded-lg border border-slate-300 px-3 py-2 text-xs"
              />
            </div>

            <div>
              <label className="mb-1 block text-xs font-semibold text-slate-700">
                Default Assignment Variant
              </label>
              <select
                value={variant}
                onChange={(e) => setVariant(e.target.value)}
                className="w-full rounded-lg border border-slate-300 px-3 py-2 text-xs"
              >
                <option value="A">Variant A – Exact Clause Retrieval</option>
                <option value="B">Variant B – Table Reasoning</option>
                <option value="C">Variant C – Historical As-On Date</option>
                <option value="D">Variant D – Conflicting Documents</option>
              </select>
            </div>

            <div>
              <label className="mb-1 block text-xs font-semibold text-slate-700">Retrieval Top-K</label>
              <input
                type="number"
                min={1}
                max={30}
                value={topK}
                onChange={(e) => setTopK(Number(e.target.value))}
                className="w-full rounded-lg border border-slate-300 px-3 py-2 text-xs"
              />
            </div>

            <div>
              <label className="mb-1 block text-xs font-semibold text-slate-700">
                Retrieval Score Threshold
              </label>
              <input
                type="number"
                step="0.05"
                min={0}
                max={1}
                value={threshold}
                onChange={(e) => setThreshold(Number(e.target.value))}
                className="w-full rounded-lg border border-slate-300 px-3 py-2 text-xs"
              />
            </div>
          </div>

          <div className="flex items-center gap-3 pt-2">
            <button
              type="submit"
              className="inline-flex items-center gap-2 rounded-lg bg-blue-600 px-4 py-2 text-xs font-semibold text-white hover:bg-blue-700"
            >
              <Save className="h-4 w-4" /> Save Settings
            </button>
            {saved && (
              <span className="inline-flex items-center gap-1 text-xs font-medium text-emerald-700">
                <CheckCircle2 className="h-4 w-4" /> Settings saved
              </span>
            )}
          </div>
        </form>
      </div>
    </AppShell>
  );
}
