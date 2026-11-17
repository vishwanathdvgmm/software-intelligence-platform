import { useState, useRef, useEffect } from 'react';
import { useChat } from '../hooks/useChat';

export function ChatView() {
  const { messages, state, error, sendMessage } = useChat();
  const [input, setInput] = useState('');
  const messagesEndRef = useRef<HTMLDivElement>(null);

  const scrollToBottom = () => {
    messagesEndRef.current?.scrollIntoView({ behavior: 'smooth' });
  };

  useEffect(() => {
    scrollToBottom();
  }, [messages, state]);

  const handleSend = () => {
    if (!input.trim() || state === 'submitting') return;
    sendMessage(input);
    setInput('');
  };

  return (
    <div className="chat-container">
      <div className="chat-history" role="log" aria-live="polite">
        {messages.map((msg) => (
          <div key={msg.id} className={`chat-message ${msg.role}`}>
            <div className="chat-message-header">
              {msg.role === 'agent' ? (
                <><div className="brand-icon" style={{ width: 16, height: 16 }} /> SIP Agent</>
              ) : (
                'You'
              )}
            </div>
            <div className="chat-message-bubble">
              <div className="markdown-content" style={{ whiteSpace: 'pre-wrap' }}>{msg.content}</div>
              {msg.sources && msg.sources.length > 0 && (
                <div className="citation-box">
                  <strong>Sources:</strong> {msg.sources.join(', ')}
                </div>
              )}
              {msg.latency_ms && (
                <div style={{ fontSize: '0.75rem', opacity: 0.5, marginTop: 8 }}>
                  Latency: {msg.latency_ms}ms
                </div>
              )}
            </div>
          </div>
        ))}

        {state === 'submitting' && (
          <div className="chat-message agent">
            <div className="chat-message-header">
              <div className="brand-icon" style={{ width: 16, height: 16 }} /> SIP Agent
            </div>
            <div className="chat-message-bubble">
              <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
                <div className="spinner" /> Thinking...
              </div>
            </div>
          </div>
        )}
        
        {error && (
          <div className="chat-message agent">
             <div className="chat-message-bubble" style={{ border: '1px solid var(--border-error)', backgroundColor: 'rgba(255,107,107,0.1)' }}>
                <strong style={{ color: 'var(--text-error)' }}>Error:</strong> {error.message}
             </div>
          </div>
        )}
        <div ref={messagesEndRef} />
      </div>

      <div className="chat-input-wrapper">
        <div className="chat-input-box">
          <textarea
            value={input}
            onChange={(e) => setInput(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === 'Enter' && !e.shiftKey) {
                e.preventDefault();
                handleSend();
              }
            }}
            placeholder="Ask about your codebase..."
            disabled={state === 'submitting'}
            aria-label="Chat input"
          />
          <div className="chat-input-actions">
            <button 
              className="btn btn-primary" 
              onClick={handleSend}
              disabled={!input.trim() || state === 'submitting'}
              aria-label="Send message"
            >
              Send
            </button>
          </div>
        </div>
      </div>
    </div>
  );
}
