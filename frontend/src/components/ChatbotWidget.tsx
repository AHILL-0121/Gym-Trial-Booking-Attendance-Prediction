"use client";

import React, { useEffect, useRef, useState } from "react";
import { AnimatePresence, motion } from "framer-motion";
import { AlertCircle, Loader2, MessageSquare, Send, Sparkles, X } from "lucide-react";
import { apiRequest } from "@/lib/api";
import type { ChatbotResponse } from "@/lib/types";

interface Message {
  id: string;
  role: "user" | "assistant";
  content: string;
  unavailable?: boolean;
}

const SUGGESTED_QUESTIONS = [
  "What classes are available?",
  "How do I book a trial session?",
  "How can I check my booking status?",
  "Can I cancel an upcoming booking?",
];

export function ChatbotWidget() {
  const [open, setOpen] = useState(false);
  const [status, setStatus] = useState<ChatbotResponse | null>(null);
  const [messages, setMessages] = useState<Message[]>([]);
  const [input, setInput] = useState("");
  const [sending, setSending] = useState(false);
  const scrollRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (!open || status) return;
    apiRequest<ChatbotResponse>("/chatbot/status")
      .then((res) => {
        setStatus(res);
        setMessages([
          {
            id: "welcome",
            role: "assistant",
            content: res.message,
            unavailable: !res.available,
          },
        ]);
      })
      .catch(() => {
        setMessages([
          {
            id: "offline",
            role: "assistant",
            content:
              "The AI assistant is currently unavailable because the backend service could not be reached.",
            unavailable: true,
          },
        ]);
      });
  }, [open, status]);

  useEffect(() => {
    scrollRef.current?.scrollTo({ top: scrollRef.current.scrollHeight, behavior: "smooth" });
  }, [messages, sending]);

  const sendMessage = async (rawText?: string) => {
    const text = (rawText ?? input).trim();
    if (!text || sending) return;

    const userMsg: Message = { id: `u-${Date.now()}`, role: "user", content: text };
    setMessages((prev) => [...prev, userMsg]);
    setInput("");
    setSending(true);

    const historyPayload = messages
      .filter((m) => m.id !== "welcome" && m.id !== "offline" && !m.unavailable)
      .slice(-8)
      .map((m) => ({ role: m.role, content: m.content }));

    try {
      const res = await apiRequest<ChatbotResponse>("/chatbot/message", {
        method: "POST",
        body: JSON.stringify({ message: text, history: historyPayload }),
      });
      setStatus(res);
      setMessages((prev) => [
        ...prev,
        {
          id: `a-${Date.now()}`,
          role: "assistant",
          content: res.message,
          unavailable: !res.available,
        },
      ]);
    } catch {
      setMessages((prev) => [
        ...prev,
        {
          id: `err-${Date.now()}`,
          role: "assistant",
          content: "The AI assistant is currently unavailable. Please try again later.",
          unavailable: true,
        },
      ]);
    } finally {
      setSending(false);
    }
  };

  return (
    <div className="fixed bottom-6 right-6 z-50">
      <AnimatePresence>
        {open && (
          <motion.div
            initial={{ opacity: 0, y: 18, scale: 0.96 }}
            animate={{ opacity: 1, y: 0, scale: 1 }}
            exit={{ opacity: 0, y: 14, scale: 0.96 }}
            transition={{ duration: 0.24, ease: [0.22, 1, 0.36, 1] }}
            className="glass-panel mb-4 flex h-[480px] w-[350px] max-w-[calc(100vw-2.5rem)] flex-col overflow-hidden rounded-2xl shadow-glass"
          >
            {/* Header */}
            <div className="flex items-center justify-between border-b border-white/10 bg-obsidian-900/90 px-4 py-3.5">
              <div className="flex items-center gap-2.5">
                <div className="flex h-8 w-8 items-center justify-center rounded-lg border border-electric-400/40 bg-electric-500/15 text-electric-glow">
                  <Sparkles className="h-4 w-4" />
                </div>
                <div>
                  <p className="text-sm font-semibold text-white">MONOLITH Concierge</p>
                  <p className="flex items-center gap-1.5 text-[11px] text-slate-400">
                    <span
                      className={`h-1.5 w-1.5 rounded-full ${
                        status?.available ? "bg-emerald-400" : "bg-amber-400"
                      }`}
                    />
                    {status?.available ? "AI Assistant Online" : "AI Assistant Unavailable"}
                  </p>
                </div>
              </div>
              <button
                onClick={() => setOpen(false)}
                className="rounded-lg p-1.5 text-slate-400 transition hover:bg-white/10 hover:text-white"
                aria-label="Close assistant"
              >
                <X className="h-4 w-4" />
              </button>
            </div>

            {/* Messages */}
            <div ref={scrollRef} className="flex-1 space-y-3 overflow-y-auto px-4 py-4">
              {messages.map((msg) => (
                <div
                  key={msg.id}
                  className={`flex ${msg.role === "user" ? "justify-end" : "justify-start"}`}
                >
                  <div
                    className={`max-w-[88%] rounded-2xl px-3.5 py-2.5 text-xs leading-relaxed ${
                      msg.role === "user"
                        ? "bg-electric-500 text-white"
                        : msg.unavailable
                        ? "border border-amber-400/25 bg-amber-500/10 text-amber-100"
                        : "border border-white/10 bg-white/[0.04] text-slate-200"
                    }`}
                  >
                    {msg.unavailable && (
                      <div className="mb-1 flex items-center gap-1.5 text-[10px] font-semibold uppercase tracking-wider text-amber-300">
                        <AlertCircle className="h-3.5 w-3.5" />
                        Service Notice
                      </div>
                    )}
                    {msg.content}
                  </div>
                </div>
              ))}
              {sending && (
                <div className="flex justify-start">
                  <div className="flex items-center gap-2 rounded-2xl border border-white/10 bg-white/[0.04] px-3.5 py-2.5 text-xs text-slate-400">
                    <Loader2 className="h-3.5 w-3.5 animate-spin text-electric-400" />
                    Thinking...
                  </div>
                </div>
              )}
            </div>

            {/* Suggested Prompts */}
            <div className="border-t border-white/[0.06] px-4 py-2.5">
              <div className="flex gap-1.5 overflow-x-auto pb-1">
                {SUGGESTED_QUESTIONS.map((q) => (
                  <button
                    key={q}
                    onClick={() => void sendMessage(q)}
                    disabled={sending}
                    className="shrink-0 rounded-full border border-white/10 bg-white/[0.03] px-3 py-1 text-[11px] text-slate-300 transition hover:border-electric-400/40 hover:text-white disabled:opacity-50"
                  >
                    {q}
                  </button>
                ))}
              </div>
            </div>

            {/* Input */}
            <form
              onSubmit={(e) => {
                e.preventDefault();
                void sendMessage();
              }}
              className="flex items-center gap-2 border-t border-white/10 bg-obsidian-900/90 p-3"
            >
              <input
                type="text"
                value={input}
                onChange={(e) => setInput(e.target.value)}
                placeholder="Ask a question..."
                className="flex-1 rounded-xl border border-white/10 bg-obsidian-950 px-3 py-2 text-xs text-white placeholder-slate-500 outline-none focus:border-electric-500"
              />
              <button
                type="submit"
                disabled={sending || !input.trim()}
                className="flex h-9 w-9 shrink-0 items-center justify-center rounded-xl bg-electric-500 text-white transition hover:bg-electric-600 disabled:opacity-40"
                aria-label="Send message"
              >
                <Send className="h-4 w-4" />
              </button>
            </form>
          </motion.div>
        )}
      </AnimatePresence>

      <motion.button
        whileHover={{ scale: 1.05 }}
        whileTap={{ scale: 0.96 }}
        onClick={() => setOpen((prev) => !prev)}
        className="ml-auto flex h-14 w-14 items-center justify-center rounded-full border border-electric-400/40 bg-electric-500 text-white shadow-electric transition hover:bg-electric-600"
        aria-label="Open concierge assistant"
      >
        {open ? <X className="h-5 w-5" /> : <MessageSquare className="h-5 w-5" />}
      </motion.button>
    </div>
  );
}
