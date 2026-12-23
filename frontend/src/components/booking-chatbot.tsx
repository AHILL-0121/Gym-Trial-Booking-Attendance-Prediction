"use client";

import { FormEvent, useRef, useState } from "react";
import { Bot, MessageCircle, RotateCcw, Send, X } from "lucide-react";
import { resetChatSession, sendChatMessage } from "@/lib/api";

interface ChatMsg {
  role: "bot" | "user";
  text: string;
}

const QUICK_PROMPTS = [
  "Any yoga trial tomorrow morning?",
  "Naalai maalai Zumba irukka?",
  "நாளை காலை கார்டியோ trial கிடைக்குமா?",
];

export function BookingChatbot() {
  const [open, setOpen] = useState(false);
  const [sessionId] = useState(() => `web-${Math.random().toString(36).slice(2, 10)}`);
  const [messages, setMessages] = useState<ChatMsg[]>([
    {
      role: "bot",
      text: "Hi! வணக்கம்! Ask me about free trial classes in English, Tamil, or Tanglish (e.g., 'Any yoga trial tomorrow morning?' or 'Naalai maalai Zumba irukka?'). I'll show live open slots and only book after you confirm.",
    },
  ]);
  const [input, setInput] = useState("");
  const [busy, setBusy] = useState(false);
  const endRef = useRef<HTMLDivElement | null>(null);

  async function send(textToSend: string) {
    const trimmed = textToSend.trim();
    if (!trimmed || busy) return;
    setMessages((prev) => [...prev, { role: "user", text: trimmed }]);
    setInput("");
    setBusy(true);
    try {
      const res = await sendChatMessage(sessionId, trimmed);
      setMessages((prev) => [...prev, { role: "bot", text: res.reply }]);
    } catch {
      setMessages((prev) => [
        ...prev,
        { role: "bot", text: "Sorry, I couldn't reach the booking assistant right now. Please try again." },
      ]);
    } finally {
      setBusy(false);
      setTimeout(() => endRef.current?.scrollIntoView({ behavior: "smooth" }), 50);
    }
  }

  async function handleSubmit(e: FormEvent) {
    e.preventDefault();
    await send(input);
  }

  async function handleReset() {
    await resetChatSession(sessionId).catch(() => {});
    setMessages([
      {
        role: "bot",
        text: "Conversation reset! வணக்கம் — what trial class would you like to try?",
      },
    ]);
  }

  return (
    <div className="fixed bottom-5 right-5 z-40">
      {!open ? (
        <button
          type="button"
          onClick={() => setOpen(true)}
          className="electric-glow inline-flex h-12 items-center gap-2 rounded-full bg-gradient-to-r from-[#2563eb] to-[#0ea5e9] px-5 text-sm font-semibold text-white transition hover:brightness-110 cursor-pointer"
        >
          <MessageCircle className="h-5 w-5" />
          AI Chat (EN / தமிழ்)
        </button>
      ) : (
        <div className="glass-panel electric-glow flex h-[480px] w-[350px] max-w-[92vw] flex-col overflow-hidden rounded-2xl border border-sky-500/30 bg-[#080b12]/95">
          {/* Header */}
          <div className="flex items-center justify-between border-b border-slate-800 bg-slate-950/90 px-4 py-3">
            <div className="flex items-center gap-2">
              <span className="flex h-8 w-8 items-center justify-center rounded-lg bg-sky-500/20 text-sky-300">
                <Bot className="h-4 w-4" />
              </span>
              <div className="leading-tight">
                <p className="text-sm font-semibold text-white">APEX AI Assistant</p>
                <p className="text-[10px] text-sky-400">English · தமிழ் · Tanglish</p>
              </div>
            </div>
            <div className="flex items-center gap-1">
              <button
                type="button"
                onClick={() => void handleReset()}
                className="rounded-lg p-1.5 text-slate-400 hover:bg-slate-800 hover:text-white cursor-pointer"
                title="Reset chat"
              >
                <RotateCcw className="h-4 w-4" />
              </button>
              <button
                type="button"
                onClick={() => setOpen(false)}
                className="rounded-lg p-1.5 text-slate-400 hover:bg-slate-800 hover:text-white cursor-pointer"
                title="Close chat"
              >
                <X className="h-4 w-4" />
              </button>
            </div>
          </div>

          {/* Messages */}
          <div className="flex-1 space-y-3 overflow-y-auto p-3.5 text-xs leading-relaxed">
            {messages.map((m, idx) => (
              <div
                key={idx}
                className={`flex ${m.role === "user" ? "justify-end" : "justify-start"}`}
              >
                <div
                  className={`max-w-[85%] whitespace-pre-wrap rounded-xl px-3.5 py-2.5 ${
                    m.role === "user"
                      ? "bg-sky-600 text-white"
                      : "border border-slate-800 bg-slate-900/90 text-slate-200"
                  }`}
                >
                  {m.text}
                </div>
              </div>
            ))}
            {busy && (
              <div className="text-[11px] text-slate-500">Checking live slots…</div>
            )}
            <div ref={endRef} />
          </div>

          {/* Quick Prompts */}
          <div className="flex gap-1.5 overflow-x-auto border-t border-slate-800/70 px-3 py-2">
            {QUICK_PROMPTS.map((q) => (
              <button
                key={q}
                type="button"
                onClick={() => void send(q)}
                className="shrink-0 rounded-full border border-slate-700 bg-slate-900 px-2.5 py-1 text-[10px] text-slate-300 transition hover:border-sky-500/50 hover:text-white cursor-pointer"
              >
                {q}
              </button>
            ))}
          </div>

          {/* Input */}
          <form onSubmit={handleSubmit} className="flex gap-2 border-t border-slate-800 p-3">
            <input
              type="text"
              value={input}
              onChange={(e) => setInput(e.target.value)}
              placeholder="Type in EN / தமிழ் / Tanglish…"
              className="h-9 flex-1 rounded-lg border border-slate-700 bg-slate-950 px-3 text-xs text-white placeholder:text-slate-500 focus:border-sky-500 focus:outline-none"
            />
            <button
              type="submit"
              disabled={busy || !input.trim()}
              className="inline-flex h-9 w-9 items-center justify-center rounded-lg bg-sky-600 text-white transition hover:bg-sky-500 disabled:opacity-50 cursor-pointer"
              aria-label="Send message"
            >
              <Send className="h-4 w-4" />
            </button>
          </form>
        </div>
      )}
    </div>
  );
}
