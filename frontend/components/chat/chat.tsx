"use client";

import { CircleAlert, Send, Square } from "lucide-react";
import {
  useCallback,
  useEffect,
  useRef,
  useState,
  type ReactNode,
} from "react";

import { api, ApiError } from "@/lib/api";
import type { ChatMessage } from "@/lib/types";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { EmptyState } from "@/components/ui/empty-state";
import { Skeleton } from "@/components/ui/skeleton";

export interface ChatProps {
  initialConversationId?: string | null;
  /** Clickable starter questions shown before the first message. */
  suggestions?: string[];
}

function formatTimestamp(value: string | undefined): string {
  if (!value) return "";
  const parsed = new Date(value);
  if (Number.isNaN(parsed.getTime())) return value;
  return parsed.toLocaleTimeString([], {
    hour: "2-digit",
    minute: "2-digit",
  });
}

const CITATION_LABEL: Record<string, string> = {
  gmp_history: "GMP history",
  ipo_detail: "IPO details",
  analysis: "Rule-based analysis",
};

function renderCitation(citation: unknown): ReactNode {
  if (citation == null || typeof citation !== "object") return null;
  const record = citation as Record<string, unknown>;
  const ipoId = record["ipo_id"];
  const type = record["type"];
  // The backend sends only type + ipo_id, so label by what was looked up.
  const name =
    record["name"] ??
    record["label"] ??
    CITATION_LABEL[String(type)] ??
    "this IPO";

  if (type === "ipo_detail" || type === "gmp_history" || type === "analysis") {
    if (ipoId != null) {
      return (
        <a
          href={`/ipos/${String(ipoId)}`}
          className="text-xs font-medium text-info underline-offset-4 hover:underline"
        >
          {String(name)}
        </a>
      );
    }
  }
  return <span className="text-xs text-muted-foreground">{String(name)}</span>;
}

function ChatMessage({ message }: { message: ChatMessage }) {
  const isUser = message.role === "user";

  return (
    <div
      className={`flex gap-3 ${
        isUser ? "flex-row-reverse" : ""
      }`}
    >
      <div className="flex flex-col gap-1.5">
        <span className={`text-xs text-muted-foreground ${isUser ? "text-right" : ""}`}>
          {isUser ? "You" : "Market Lens"}
        </span>
        <div className={`max-w-[85%] ${
          isUser
            ? "ml-auto rounded-2xl rounded-tr-sm bg-primary p-3 text-primary-foreground"
            : "rounded-2xl rounded-tl-sm bg-muted p-3"
        }`}>
          <div className="prose prose-sm text-sm leading-6 max-w-none">
            {message.content.split("\n").map((paragraph, index) => (
              <p key={index} className="mb-2 last:mb-0">
                {paragraph}
              </p>
            ))}
          </div>
          {(message.citations?.length ?? 0) > 0 && (
            <div className="mt-2 flex flex-wrap gap-1.5">
              {message.citations?.map((citation, index) => (
                <span key={index} className="text-[10px] text-muted-foreground">
                  {renderCitation(citation)}
                </span>
              ))}
            </div>
          )}
          <p className="mt-2 text-[10px] text-muted-foreground">
            {formatTimestamp(message.createdAt)}
            {message.dataAsOf ? ` · data as of ${message.dataAsOf}` : ""}
          </p>
        </div>
      </div>
    </div>
  );
}

function StreamPlaceholder() {
  return (
    <div className="flex flex-col gap-1.5">
      <span className="text-xs text-muted-foreground">
        Market Lens
      </span>
      <div className="w-3/4 rounded-2xl rounded-tl-sm bg-muted p-3">
        <Skeleton className="h-4 w-1/2 mb-2" />
        <Skeleton className="h-4 w-3/4" />
      </div>
    </div>
  );
}

export function Chat({ initialConversationId, suggestions = [] }: ChatProps) {
  const [conversationId, setConversationId] = useState<string | null>(
    initialConversationId ?? null,
  );
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [inputValue, setInputValue] = useState("");
  const [streaming, setStreaming] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const abortRef = useRef<AbortController | null>(null);

  const stopStreaming = useCallback(() => {
    if (abortRef.current) {
      abortRef.current.abort();
      abortRef.current = null;
    }
    setStreaming(false);
    setError(null);
  }, []);

  useEffect(() => {
    return () => {
      stopStreaming();
    };
  }, [stopStreaming]);

  const handleSubmit = async (event: React.FormEvent) => {
    event.preventDefault();
    const message = inputValue.trim();
    if (!message || streaming) return;

    setError(null);
    const optimisticMessage: ChatMessage = {
      id: `msg-${Date.now()}`,
      role: "user",
      content: message,
      createdAt: new Date().toISOString(),
    };

    setMessages((previous) => [...previous, optimisticMessage]);
    setInputValue("");
    setStreaming(true);

    const assistantId = `msg-${Date.now() + 1}`;
    setMessages((previous) => [
      ...previous,
      {
        id: assistantId,
        role: "assistant",
        content: "",
        createdAt: new Date().toISOString(),
      },
    ]);

    let currentDataAsOf: string | null = null;
    let currentCitations: ChatMessage["citations"] = [];

    try {
      abortRef.current = new AbortController();
      const stream = api.chat(message, conversationId);

      for await (const event of stream) {
        if (event.type === "thinking") {
          continue;
        }

        if (event.type === "error") {
          const detail = (event.data as Record<string, unknown>)?.message ??
            "Chat failed.";
          setError(String(detail));
          break;
        }

        if (event.type === "content") {
          const delta = (event.data as Record<string, unknown>)?.delta ?? "";
          setMessages((previous) =>
            previous.map((item) =>
              item.id === assistantId
                ? { ...item, content: item.content + String(delta) }
                : item,
            ),
          );
          continue;
        }

        if (event.type === "done") {
          const done = event.data as Record<string, unknown>;
          const rawDataAsOf = done?.data_as_of;
          currentDataAsOf = rawDataAsOf == null ? null : String(rawDataAsOf);
          const citations = done?.citations ?? [];
          if (Array.isArray(citations)) {
            currentCitations = citations as ChatMessage["citations"];
          }
          setConversationId(String(done?.conversation_id ?? conversationId ?? ""));
          break;
        }
      }
    } catch (caught) {
      if (caught instanceof Error && caught.name === "AbortError") {
        setStreaming(false);
        return;
      }
      setError(
        caught instanceof ApiError
          ? caught.message
          : "Could not reach the chat backend.",
      );
    } finally {
      setStreaming(false);
      abortRef.current = null;

      setMessages((previous) =>
        previous.map((item) =>
          item.id === assistantId
            ? {
                ...item,
                dataAsOf: currentDataAsOf,
                citations: currentCitations,
                refusal:
                  (currentCitations?.length ?? 0) === 0 &&
                  !currentDataAsOf &&
                  item.content.includes("couldn't find"),
              }
            : item,
        ),
      );
    }
  };

  if (error) {
    return (
      <div className="px-4 pb-4 sm:px-6">
        <Alert variant="destructive">
          <CircleAlert />
          <AlertTitle>Something went wrong</AlertTitle>
          <AlertDescription>
            <p>{error}</p>
            <Button
              variant="outline"
              size="sm"
              className="mt-2"
              onClick={() => {
                setError(null);
                setStreaming(false);
              }}
            >
              Try again
            </Button>
          </AlertDescription>
        </Alert>
      </div>
    );
  }

  return (
    <div className="space-y-4">
      <div className="flex-1 min-h-[300px] overflow-y-auto space-y-4 px-4 sm:px-6">
        {messages.length === 0 ? (
          <div className="space-y-4 py-6">
            <EmptyState
              title="Ask about any tracked IPO"
              description="Name a company and get a grounded answer from the latest scraped data, its GMP history and stored analysis."
            />
            {suggestions.length > 0 ? (
              <div className="flex flex-wrap justify-center gap-2">
                {suggestions.map((suggestion) => (
                  <Button
                    key={suggestion}
                    type="button"
                    variant="outline"
                    size="sm"
                    className="rounded-full font-normal"
                    onClick={() => setInputValue(suggestion)}
                  >
                    {suggestion}
                  </Button>
                ))}
              </div>
            ) : null}
          </div>
        ) : (
          <>
            {messages.map((message) =>
              // The answer bubble exists before its first word: show the
              // skeleton in its place, and nothing if it ended empty (Stop).
              message.role === "assistant" && !message.content ? (
                streaming ? <StreamPlaceholder key={message.id} /> : null
              ) : (
                <ChatMessage key={message.id} message={message} />
              ),
            )}
          </>
        )}
      </div>

      <form onSubmit={handleSubmit} className="flex gap-2 px-4 pb-4 sm:px-6">
        <Input
          autoFocus
          disabled={streaming}
          value={inputValue}
          onChange={(event) => setInputValue(event.target.value)}
          placeholder="Ask about an IPO by name…"
          className="h-9 flex-1"
        />
        {streaming ? (
          <Button type="button" variant="outline" size="lg" onClick={stopStreaming} aria-label="Stop streaming">
            <Square /> Stop
          </Button>
        ) : (
          <Button type="submit" size="lg" disabled={!inputValue.trim()}>
            <Send /> Send
          </Button>
        )}
      </form>
    </div>
  );
}
