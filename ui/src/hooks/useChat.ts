import { useState, useCallback, useEffect } from "react";
import { ChatMessage, ActionState } from "../types";
import { chatApi } from "../api";

const HISTORIES_STORAGE_KEY = "sip_chat_histories_by_expert";

export function useChat(activeExpertId: string = "default") {
  const [histories, setHistories] = useState<Record<string, ChatMessage[]>>(() => {
    try {
      const saved = localStorage.getItem(HISTORIES_STORAGE_KEY);
      return saved ? JSON.parse(saved) : {};
    } catch {
      return {};
    }
  });

  const [state, setState] = useState<ActionState>("idle");
  const [error, setError] = useState<Error | null>(null);

  // Derive current expert's messages
  const currentKey = activeExpertId || "default";
  const messages = histories[currentKey] || [];

  // Persist histories whenever they change
  useEffect(() => {
    try {
      localStorage.setItem(HISTORIES_STORAGE_KEY, JSON.stringify(histories));
    } catch {
      // ignore storage quota issues
    }
  }, [histories]);

  const clearMessages = useCallback(() => {
    setHistories((prev) => {
      const updated = { ...prev, [currentKey]: [] };
      return updated;
    });
  }, [currentKey]);

  const addSystemMessage = useCallback((content: string) => {
    const sysMsg: ChatMessage = {
      id: Date.now().toString(),
      role: "system",
      content,
    };
    setHistories((prev) => ({
      ...prev,
      [currentKey]: [...(prev[currentKey] || []), sysMsg],
    }));
  }, [currentKey]);

  const sendMessage = useCallback(
    async (content: string, expertId?: string) => {
      const targetKey = expertId || currentKey;
      const userMsgId = Date.now().toString();
      const userMsg: ChatMessage = { id: userMsgId, role: "user", content };

      setHistories((prev) => ({
        ...prev,
        [targetKey]: [...(prev[targetKey] || []), userMsg],
      }));

      setState("submitting");
      setError(null);

      try {
        const response = await chatApi.sendMessage({
          query: content,
          expert_id: expertId,
        });

        const agentMsg: ChatMessage = {
          id: (Date.now() + 1).toString(),
          role: "agent",
          content: response.reply,
          sources: response.sources,
          latency_ms: response.latency_ms,
        };

        setHistories((prev) => ({
          ...prev,
          [targetKey]: [...(prev[targetKey] || []), agentMsg],
        }));
        setState("success");
      } catch (err) {
        if (err instanceof Error) {
          setError(err);
        } else {
          setError(new Error("Unknown chat error"));
        }
        setState("error");
      }
    },
    [currentKey],
  );

  return {
    messages,
    state,
    error,
    sendMessage,
    clearMessages,
    addSystemMessage,
  };
}
