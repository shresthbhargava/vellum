"use client";

import React, { useState } from "react";
import { apiFetch } from "@/lib/api";

export type ChatMessage = { role: "user" | "assistant"; content: string };

type Props = {
  sessionId: string;
  messages: ChatMessage[];
  setMessages: React.Dispatch<React.SetStateAction<ChatMessage[]>>;
};

export default function ReportChat({ sessionId, messages, setMessages }: Props) {
  const [question, setQuestion] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [truncated, setTruncated] = useState(false);

  const ask = async (event: React.FormEvent) => {
    event.preventDefault();
    const text = question.trim();
    if (text.length < 2 || busy) return;
    setBusy(true);
    setError("");
    try {
      const response = await apiFetch(`/api/reports/${sessionId}/chat`, {
        method: "POST",
        body: JSON.stringify({ question: text, history: messages.slice(-6) }),
      });
      if (!response.ok) {
        throw new Error(response.status === 429 ? "Too many requests. Wait a minute." : "Could not answer right now.");
      }
      const { answer, report_truncated } = await response.json();
      setTruncated(Boolean(report_truncated));
      setMessages((previous) => [...previous, { role: "user", content: text }, { role: "assistant", content: answer.slice(0, 2000) }]);
      setQuestion("");
    } catch (problem) {
      setError(problem instanceof Error ? problem.message : "Could not answer right now.");
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="card-3d glass-card rounded-xl p-6 no-print">
      <h3 className="text-xs font-mono font-bold uppercase tracking-widest text-accent mb-2">ASK ABOUT THIS REPORT</h3>
      <p className="text-sm text-neutral-400 mb-4">
        Answers come from this report only and can be wrong. The conversation is not saved.
      </p>
      <div className="space-y-3 mb-3" aria-live="polite">
        {messages.map((message, index) => (
          <p
            key={index}
            className={`text-sm whitespace-pre-wrap rounded-lg p-3 ${
              message.role === "user" ? "bg-zinc-900 text-white" : "bg-accent/5 border border-accent/20 text-neutral-200"
            }`}
          >
            {message.content}
          </p>
        ))}
      </div>
      {truncated && (
        <p className="text-xs text-neutral-500 mb-2">This report is long, so the end of the document was left out.</p>
      )}
      {error && <p role="alert" className="text-xs text-red-400 mb-2">{error}</p>}
      <form onSubmit={ask} className="flex gap-2">
        <input
          aria-label="Your question"
          value={question}
          maxLength={500}
          onChange={(event) => setQuestion(event.target.value)}
          placeholder="What are the biggest risks?"
          className="flex-1 bg-black border border-zinc-800 rounded px-3 py-2 text-sm text-white"
        />
        <button
          type="submit"
          disabled={busy || question.trim().length < 2}
          className="px-4 py-2 rounded bg-amber-500 text-black text-xs font-bold disabled:opacity-40"
        >
          {busy ? "Thinking..." : "Ask"}
        </button>
      </form>
    </div>
  );
}
