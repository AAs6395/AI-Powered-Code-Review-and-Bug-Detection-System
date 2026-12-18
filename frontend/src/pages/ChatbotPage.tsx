import React, { useEffect, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { Bot, Search, Send } from "lucide-react";
import { AppLayout } from "../components/Layout";
import { Button, Card } from "../components/ui/primitives";
import { api } from "../lib/api";

export function ChatbotPage() {
  const { id = "" } = useParams();
  const [question, setQuestion] = useState("");
  const [conversationId, setConversationId] = useState<number | null>(null);
  const [messages, setMessages] = useState<any[]>([]);
  const [searchResults, setSearchResults] = useState<any[]>([]);
  const [provider, setProvider] = useState("auto");
  const [loading, setLoading] = useState(false);

  const samplePrompts = [
    "How does authentication work?",
    "Where is the database connection implemented?",
    "Which functions call this API?",
    "Where is the likely cause of a bug?",
  ];

  useEffect(() => {
    api.get(`/api/rag/repositories/${id}/conversations`).then((res) => {
      if (res.data.length > 0) {
        setConversationId(res.data[0].id);
        setMessages(res.data[0].messages || []);
      }
    });
  }, [id]);

  const askQuestion = async (qText: string) => {
    if (!qText.trim()) return;
    setLoading(true);
    setMessages((prev) => [...prev, { role: "user", content: qText, citations: [] }]);
    setQuestion("");
    try {
      const [chatRes, searchRes] = await Promise.all([
        api.post(`/api/rag/repositories/${id}/chat`, {
          question: qText,
          conversation_id: conversationId,
          llm_provider: provider,
        }),
        api.post(`/api/rag/repositories/${id}/search`, { query: qText, top_k: 5 }),
      ]);
      setConversationId(chatRes.data.conversation_id);
      setSearchResults(searchRes.data.results || []);
      setMessages((prev) => [
        ...prev,
        {
          role: "assistant",
          content: chatRes.data.answer,
          citations: chatRes.data.citations,
          latency_ms: chatRes.data.latency_ms,
          provider: chatRes.data.provider,
        },
      ]);
    } finally {
      setLoading(false);
    }
  };

  return (
    <AppLayout>
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-4 max-w-7xl mx-auto h-[calc(100vh-3rem)]">
        <Card className="lg:col-span-8 flex flex-col overflow-hidden">
          <div className="px-5 py-3 border-b border-border flex flex-wrap items-center justify-between gap-2">
            <div className="flex items-center gap-2 font-semibold text-sm">
              <Bot className="h-5 w-5 text-primary" />
              AI Codebase Chatbot (Hybrid RAG + Call-Graph)
            </div>
            <select
              value={provider}
              onChange={(e) => setProvider(e.target.value)}
              className="rounded-lg border border-border bg-background px-2.5 py-1 text-xs"
            >
              <option value="auto">Auto LLM</option>
              <option value="gemini">Gemini</option>
              <option value="openai">OpenAI</option>
              <option value="ollama">Ollama</option>
              <option value="local_heuristic">Local RAG Summary</option>
            </select>
          </div>

          <div className="flex-1 overflow-y-auto p-5 space-y-4">
            {messages.length === 0 && (
              <div className="space-y-3 py-6">
                <p className="text-sm text-muted-foreground">
                  Ask questions about architecture, bugs, security, or symbol relationships:
                </p>
                <div className="flex flex-wrap gap-2">
                  {samplePrompts.map((p) => (
                    <button
                      key={p}
                      onClick={() => askQuestion(p)}
                      className="rounded-lg border border-border px-3 py-1.5 text-xs hover:bg-muted"
                    >
                      {p}
                    </button>
                  ))}
                </div>
              </div>
            )}

            {messages.map((m, idx) => (
              <div
                key={idx}
                className={`rounded-xl p-4 text-sm space-y-2 ${
                  m.role === "user"
                    ? "bg-primary/10 border border-primary/30 ml-8"
                    : "bg-muted/50 border border-border mr-4"
                }`}
              >
                <div className="flex items-center justify-between text-xs font-semibold text-muted-foreground">
                  <span>{m.role === "user" ? "You" : "CodeGuard RAG"}</span>
                  {m.latency_ms !== undefined && <span>{m.latency_ms}ms</span>}
                </div>
                <div className="whitespace-pre-wrap leading-relaxed">{m.content}</div>
                {m.citations?.length > 0 && (
                  <div className="pt-2 border-t border-border/60 flex flex-wrap gap-2">
                    {m.citations.map((c: any) => (
                      <Link
                        key={`${c.file_path}:${c.start_line}`}
                        to={`/repositories/${id}/viewer?file=${encodeURIComponent(c.file_path)}`}
                        className="rounded-md bg-card border border-border px-2 py-1 text-[11px] font-mono hover:border-primary"
                      >
                        {c.file_path}:{c.start_line}-{c.end_line} ({c.symbol_name})
                      </Link>
                    ))}
                  </div>
                )}
              </div>
            ))}
          </div>

          <form
            onSubmit={(e: React.FormEvent) => {
              e.preventDefault();
              askQuestion(question);
            }}
            className="p-3 border-t border-border flex gap-2"
          >
            <input
              value={question}
              onChange={(e) => setQuestion(e.target.value)}
              placeholder="Ask about functions, auth flows, bugs, or dependencies..."
              className="flex-1 rounded-lg border border-border bg-background px-3 py-2 text-sm"
            />
            <Button type="submit" disabled={loading}>
              <Send className="h-4 w-4" />
              {loading ? "Searching..." : "Ask"}
            </Button>
          </form>
        </Card>

        <Card className="lg:col-span-4 p-4 overflow-y-auto space-y-3">
          <div className="flex items-center gap-2 text-xs font-semibold uppercase tracking-wider text-muted-foreground">
            <Search className="h-4 w-4" />
            Hybrid Retrieved Chunks
          </div>
          {searchResults.map((r) => (
            <div key={r.chunk_id} className="rounded-lg border border-border p-3 text-xs space-y-1.5">
              <div className="font-mono font-semibold text-primary">
                {r.file_path}:{r.start_line}-{r.end_line}
              </div>
              <div className="flex items-center justify-between text-muted-foreground">
                <span>
                  {r.symbol_name} ({r.symbol_type})
                </span>
                <span>score {r.score}</span>
              </div>
              <div className="flex flex-wrap gap-1">
                {r.match_reasons?.map((mr: string) => (
                  <span key={mr} className="rounded bg-muted px-1.5 py-0.5 text-[10px]">
                    {mr}
                  </span>
                ))}
              </div>
            </div>
          ))}
        </Card>
      </div>
    </AppLayout>
  );
}
