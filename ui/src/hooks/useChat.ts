import { useState, useCallback } from 'react';
import { ChatMessage, ActionState } from '../types';
import { chatApi } from '../api';

export function useChat() {
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [state, setState] = useState<ActionState>('idle');
  const [error, setError] = useState<Error | null>(null);

  const sendMessage = useCallback(async (content: string) => {
    const userMsgId = Date.now().toString();
    const userMsg: ChatMessage = { id: userMsgId, role: 'user', content };
    
    setMessages(prev => [...prev, userMsg]);
    setState('submitting');
    setError(null);

    try {
      const response = await chatApi.sendMessage({ query: content });
      
      const agentMsg: ChatMessage = {
        id: (Date.now() + 1).toString(),
        role: 'agent',
        content: response.reply,
        sources: response.sources,
        latency_ms: response.latency_ms,
      };
      
      setMessages(prev => [...prev, agentMsg]);
      setState('success');
    } catch (err) {
      if (err instanceof Error) {
        setError(err);
      } else {
        setError(new Error('Unknown chat error'));
      }
      setState('error');
    }
  }, []);

  return { messages, state, error, sendMessage, setMessages };
}
