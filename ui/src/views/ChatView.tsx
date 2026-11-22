import { useState, useRef, useEffect, useCallback, useMemo } from "react";
import { useChat } from "../hooks/useChat";
import { expertApi, documentApi } from "../api";
import { Expert, DocumentItem } from "../types";
import { MarkdownRenderer } from "../components/MarkdownRenderer";

export function ChatView() {
  const [experts, setExperts] = useState<Expert[]>([]);
  const [selectedExpertId, setSelectedExpertId] = useState<string>("");
  const { messages, state, error, sendMessage, clearMessages, addSystemMessage } = useChat(selectedExpertId);
  const [input, setInput] = useState("");
  const [isEvidenceOpen, setIsEvidenceOpen] = useState(true);
  const [selectedMessageId, setSelectedMessageId] = useState<string | null>(null);
  const [uploadStatus, setUploadStatus] = useState<string | null>(null);
  const [liveDocuments, setLiveDocuments] = useState<DocumentItem[]>([]);
  const messagesEndRef = useRef<HTMLDivElement>(null);
  const fileInputRef = useRef<HTMLInputElement>(null);

  const fetchExperts = useCallback(async () => {
    try {
      const data = await expertApi.listExperts();
      setExperts(data);
      if (data.length > 0 && !selectedExpertId) {
        const active = data.find((e) => e.status === "active");
        setSelectedExpertId(active ? active.id : data[0].id);
      }
    } catch {
      // API might be in offline mode
    }
  }, [selectedExpertId]);

  const fetchLiveDocs = useCallback(async () => {
    try {
      const docs = await documentApi.listDocuments();
      setLiveDocuments(docs);
    } catch {
      // offline fallback
    }
  }, []);

  useEffect(() => {
    fetchExperts();
    fetchLiveDocs();
  }, [fetchExperts, fetchLiveDocs]);

  const scrollToBottom = () => {
    messagesEndRef.current?.scrollIntoView({ behavior: "smooth" });
  };

  useEffect(() => {
    scrollToBottom();
  }, [messages, state]);

  const handleSend = () => {
    if (!input.trim() || state === "submitting") return;
    sendMessage(input, selectedExpertId || undefined);
    setInput("");
  };

  const handleKeyDown = (e: React.KeyboardEvent<HTMLTextAreaElement>) => {
    if (e.key === "Enter" && !e.shiftKey) {
      e.preventDefault();
      handleSend();
    }
  };

  const currentExpert = experts.find((e) => e.id === selectedExpertId);

  // File Upload Ingestion
  const handleFileUpload = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;

    try {
      setUploadStatus(`Ingesting ${file.name}...`);
      const reader = new FileReader();
      const isBinary = /\.(pdf|docx|doc|epub|zip|bin)$/i.test(file.name);

      reader.onload = async (event) => {
        const content = event.target?.result as string;
        if (!content) {
          setUploadStatus("Failed: Empty file.");
          setTimeout(() => setUploadStatus(null), 4000);
          return;
        }

        try {
          const res = await documentApi.uploadDocument({
            filename: file.name,
            content,
            software_name: currentExpert ? currentExpert.name : "User Upload",
            expert_id: selectedExpertId || null,
          });
          setUploadStatus(`✓ Indexed ${file.name} (${res.chunks_indexed} chunks) into Library`);
          if (addSystemMessage) {
            addSystemMessage(`Document **${file.name}** successfully ingested and indexed into Knowledge Library (${res.chunks_indexed} chunks).`);
          }
          fetchLiveDocs();
          setTimeout(() => setUploadStatus(null), 5000);
        } catch (err: unknown) {
          const msg = err instanceof Error ? err.message : String(err);
          setUploadStatus(`Upload failed: ${msg}`);
          setTimeout(() => setUploadStatus(null), 5000);
        }
      };

      if (isBinary) {
        reader.readAsDataURL(file);
      } else {
        reader.readAsText(file);
      }
    } catch (err: unknown) {
      const msg = err instanceof Error ? err.message : String(err);
      setUploadStatus(`Error reading file: ${msg}`);
      setTimeout(() => setUploadStatus(null), 4000);
    } finally {
      if (fileInputRef.current) fileInputRef.current.value = "";
    }
  };

  // Determine active evidence to show in Right Zone
  const activeMessage = useMemo(() => {
    if (selectedMessageId) {
      const found = messages.find((m) => m.id === selectedMessageId);
      if (found) return found;
    }
    const agentMsgs = messages.filter((m) => m.role === "agent");
    return agentMsgs[agentMsgs.length - 1] || null;
  }, [messages, selectedMessageId]);

  const evidenceState = useMemo(() => {
    if (activeMessage) {
      if (activeMessage.sources && activeMessage.sources.length > 0) {
        return {
          type: "query_evidence" as const,
          sources: activeMessage.sources,
          latency: activeMessage.latency_ms,
        };
      }
      return {
        type: "direct_reasoning" as const,
        sources: [] as string[],
        latency: activeMessage.latency_ms,
      };
    }
    // No message active yet: show live knowledge library documents
    return {
      type: "library_preview" as const,
      sources: liveDocuments.map((d) => d.title || d.url),
      latency: undefined,
    };
  }, [activeMessage, liveDocuments]);

  return (
    <div className="three-zone-chat">
      {/* Middle Zone: Conversational Synthesis */}
      <div className="synthesis-zone">
        {/* Synthesis Zone Header */}
        <div className="synthesis-header">
          <div>
            <div className="synthesis-title">Conversational Synthesis</div>
            <div className="synthesis-subtitle">
              {currentExpert ? currentExpert.name : "Domain Expert"} ·{" "}
              {currentExpert?.description || "Specialized software architecture synthesis"}
            </div>
          </div>

          <div style={{ display: "flex", alignItems: "center", gap: "0.75rem" }}>
            <select
              id="expert-select"
              className="input-control"
              value={selectedExpertId}
              onChange={(e) => setSelectedExpertId(e.target.value)}
              style={{
                width: "auto",
                minWidth: "210px",
                padding: "0.3rem 0.75rem",
                fontSize: "0.82rem",
                borderRadius: "var(--radius-md)",
              }}
            >
              {experts.length === 0 ? (
                <option value="">Default Intelligence Agent</option>
              ) : (
                experts.map((exp) => (
                  <option key={exp.id} value={exp.id}>
                    {exp.name} ({exp.status})
                  </option>
                ))
              )}
            </select>

            {messages.length > 0 && (
              <button
                type="button"
                onClick={clearMessages}
                className="btn btn-secondary"
                style={{
                  fontSize: "0.78rem",
                  padding: "0.3rem 0.65rem",
                }}
                title="Clear current conversation for this expert"
              >
                Clear
              </button>
            )}

            {/* Toggle Evidence Panel Button */}
            <button
              type="button"
              className="collapse-btn"
              onClick={() => setIsEvidenceOpen(!isEvidenceOpen)}
              title={isEvidenceOpen ? "Collapse Evidence Panel" : "Expand Evidence Panel"}
              style={{
                border: "1px solid var(--charcoal-600)",
                borderRadius: "var(--radius-md)",
                padding: "0.35rem 0.5rem",
              }}
            >
              <svg
                width="16"
                height="16"
                viewBox="0 0 24 24"
                fill="none"
                stroke="currentColor"
                strokeWidth="2"
                strokeLinecap="round"
                strokeLinejoin="round"
              >
                {isEvidenceOpen ? (
                  <polyline points="9 18 15 12 9 6" />
                ) : (
                  <polyline points="15 18 9 12 15 6" />
                )}
              </svg>
            </button>
          </div>
        </div>

        {/* Chat History */}
        <div className="chat-history" role="log" aria-live="polite">
          {messages.length === 0 && (
            <div
              style={{
                margin: "auto",
                textAlign: "center",
                color: "var(--ivory-400)",
                padding: "2rem",
              }}
            >
              <div
                className="brand-icon"
                style={{
                  width: 38,
                  height: 38,
                  margin: "0 auto 1.25rem",
                  borderRadius: "var(--radius-md)",
                }}
              />
              <h3
                style={{
                  color: "var(--palette-white)",
                  marginBottom: "0.5rem",
                  fontSize: "1.15rem",
                }}
              >
                {currentExpert ? currentExpert.name : "Software Intelligence Platform"}
              </h3>
              <p
                style={{
                  maxWidth: "460px",
                  margin: "0 auto",
                  fontSize: "0.88rem",
                  color: "var(--ivory-300)",
                }}
              >
                {currentExpert
                  ? `Specialized in ${currentExpert.description}. Ask questions within this domain.`
                  : "Ask technical questions about your codebase, documentation, or architecture."}
              </p>
            </div>
          )}

          {messages.map((msg) => (
            <div
              key={msg.id}
              className={`chat-message ${msg.role}`}
              onClick={() => setSelectedMessageId(msg.id)}
            >
              <div className="chat-message-header">
                {msg.role === "agent" ? (currentExpert ? currentExpert.name : "Assistant") : msg.role === "system" ? "System" : "You"}
              </div>
              <div className="chat-message-bubble">
                {msg.role === "agent" || msg.role === "system" ? (
                  <MarkdownRenderer content={msg.content} />
                ) : (
                  <div style={{ whiteSpace: "pre-wrap" }}>{msg.content}</div>
                )}

                {/* Sources Pill Badge */}
                {msg.role === "agent" && msg.sources && msg.sources.length > 0 && (
                  <div>
                    <button
                      type="button"
                      className="sources-pill"
                      onClick={(e) => {
                        e.stopPropagation();
                        setSelectedMessageId(msg.id);
                        if (!isEvidenceOpen) setIsEvidenceOpen(true);
                      }}
                    >
                      <svg
                        width="12"
                        height="12"
                        viewBox="0 0 24 24"
                        fill="none"
                        stroke="currentColor"
                        strokeWidth="2.5"
                        strokeLinecap="round"
                        strokeLinejoin="round"
                      >
                        <path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z" />
                        <polyline points="14 2 14 8 20 8" />
                      </svg>
                      {msg.sources.length} Sources
                    </button>
                  </div>
                )}
              </div>
            </div>
          ))}

          {state === "submitting" && (
            <div className="chat-message agent">
              <div className="chat-message-header">
                {currentExpert ? currentExpert.name : "Assistant"}
              </div>
              <div className="chat-message-bubble">
                <div style={{ display: "flex", alignItems: "center", gap: 10 }}>
                  <div className="spinner" />
                  <span style={{ color: "var(--palette-cream)" }}>
                    Resolving child chunks to parent sections &amp; synthesizing answer...
                  </span>
                </div>
              </div>
            </div>
          )}

          {error && (
            <div className="chat-message agent">
              <div
                className="chat-message-bubble"
                style={{
                  border: "1px solid var(--border-error)",
                  backgroundColor: "rgba(248, 113, 113, 0.12)",
                  color: "#fca5a5",
                }}
              >
                <strong>Error:</strong> {error.message || String(error)}
              </div>
            </div>
          )}

          <div ref={messagesEndRef} />
        </div>

        {/* Floating Input Dock with Plus Button for Document Ingestion */}
        <div className="chat-input-wrapper">
          {uploadStatus && (
            <div
              style={{
                fontSize: "0.78rem",
                padding: "0.25rem 0.75rem",
                marginBottom: "0.5rem",
                borderRadius: "var(--radius-md)",
                backgroundColor: "var(--charcoal-800)",
                border: "1px solid var(--charcoal-600)",
                color: uploadStatus.startsWith("✓") ? "var(--state-success)" : "var(--palette-cream)",
                display: "inline-flex",
                alignItems: "center",
                gap: "6px",
              }}
            >
              {uploadStatus}
            </div>
          )}
          <div className="chat-input-box">
            {/* Plus / Attach Button for Documents */}
            <button
              type="button"
              className="attach-btn"
              onClick={() => fileInputRef.current?.click()}
              title="Add Document to Knowledge Base (.md, .txt, .py, .pdf)"
              aria-label="Add Document"
            >
              <svg
                width="16"
                height="16"
                viewBox="0 0 24 24"
                fill="none"
                stroke="currentColor"
                strokeWidth="2.5"
                strokeLinecap="round"
                strokeLinejoin="round"
              >
                <line x1="12" y1="5" x2="12" y2="19" />
                <line x1="5" y1="12" x2="19" y2="12" />
              </svg>
            </button>
            <input
              type="file"
              ref={fileInputRef}
              onChange={handleFileUpload}
              accept=".pdf,.docx,.doc,.txt,.md,.markdown,.rst,.py,.ts,.tsx,.js,.jsx,.java,.go,.rs,.c,.cpp,.h,.cs,.sql,.sh,.bash,.json,.yaml,.yml,.toml,.csv,.tsv,text/*"
              style={{ display: "none" }}
            />
            <textarea
              value={input}
              onChange={(e) => setInput(e.target.value)}
              onKeyDown={handleKeyDown}
              placeholder="Ask SIP anything..."
              rows={1}
              aria-label="Ask SIP anything"
            />
            <button
              type="button"
              onClick={handleSend}
              disabled={!input.trim() || state === "submitting"}
              className="btn btn-primary"
              style={{
                borderRadius: "var(--radius-lg)",
                padding: "0.45rem 1rem",
                fontSize: "0.85rem",
              }}
            >
              Send
            </button>
          </div>
        </div>
      </div>

      {/* Right Zone: Evidence Panel */}
      <div className={`evidence-zone ${isEvidenceOpen ? "" : "collapsed"}`}>
        <div className="evidence-header">
          <div className="evidence-title-group">
            <div className="evidence-title">Evidence</div>
            <div className="verified-badge">
              <svg
                width="11"
                height="11"
                viewBox="0 0 24 24"
                fill="none"
                stroke="currentColor"
                strokeWidth="3"
                strokeLinecap="round"
                strokeLinejoin="round"
              >
                <polyline points="20 6 9 17 4 12" />
              </svg>
              Verified
            </div>
          </div>
          <button
            type="button"
            className="collapse-btn"
            onClick={() => setIsEvidenceOpen(false)}
            title="Collapse Evidence Panel"
          >
            <svg
              width="14"
              height="14"
              viewBox="0 0 24 24"
              fill="none"
              stroke="currentColor"
              strokeWidth="2"
              strokeLinecap="round"
              strokeLinejoin="round"
            >
              <line x1="18" y1="6" x2="6" y2="18" />
              <line x1="6" y1="6" x2="18" y2="18" />
            </svg>
          </button>
        </div>

        <div className="evidence-content">
          {evidenceState.type === "query_evidence" && (
            <>
              {evidenceState.sources.map((src, idx) => (
                <div key={idx} className="source-card">
                  <div className="source-label">Source 0{idx + 1}</div>
                  <div className="source-name">
                    {src.startsWith("http://") || src.startsWith("https://") ? (
                      <a
                        href={src}
                        target="_blank"
                        rel="noreferrer"
                        style={{ color: "var(--palette-cream)", textDecoration: "underline" }}
                      >
                        {src.replace(/^https?:\/\//, "")}
                      </a>
                    ) : (
                      src
                    )}
                  </div>
                </div>
              ))}
            </>
          )}

          {evidenceState.type === "direct_reasoning" && (
            <div
              style={{
                padding: "1.25rem 1rem",
                color: "var(--ivory-400)",
                fontSize: "0.85rem",
                textAlign: "center",
                background: "var(--charcoal-800)",
                borderRadius: "var(--radius-md)",
                border: "1px dashed var(--charcoal-600)",
                marginBottom: "1rem",
              }}
            >
              <div style={{ color: "var(--palette-cream)", fontWeight: 600, marginBottom: "0.35rem" }}>
                Direct Reasoning (Zero Chunks)
              </div>
              <div>
                No indexed evidence chunks matched this query. The response was synthesized using the expert's intrinsic domain intelligence.
              </div>
            </div>
          )}

          {evidenceState.type === "library_preview" && (
            <>
              {liveDocuments.length > 0 ? (
                <>
                  <div
                    style={{
                      fontSize: "0.78rem",
                      color: "var(--ivory-400)",
                      textTransform: "uppercase",
                      letterSpacing: "0.05em",
                      marginBottom: "0.75rem",
                    }}
                  >
                    Indexed Sources ({liveDocuments.length})
                  </div>
                  {liveDocuments.slice(0, 6).map((doc, idx) => (
                    <div key={doc.id || idx} className="source-card">
                      <div className="source-label">
                        Source 0{idx + 1} · {doc.document_type.toUpperCase()}
                      </div>
                      <div className="source-name">{doc.title || doc.url}</div>
                      <div style={{ fontSize: "0.75rem", color: "var(--ivory-400)", marginTop: "0.25rem" }}>
                        {doc.chunk_count} chunks indexed
                      </div>
                    </div>
                  ))}
                </>
              ) : (
                <div
                  style={{
                    padding: "1.25rem 1rem",
                    color: "var(--ivory-400)",
                    fontSize: "0.85rem",
                    textAlign: "center",
                    background: "var(--charcoal-800)",
                    borderRadius: "var(--radius-md)",
                    border: "1px dashed var(--charcoal-600)",
                    marginBottom: "1rem",
                  }}
                >
                  <div style={{ color: "var(--palette-cream)", fontWeight: 600, marginBottom: "0.35rem" }}>
                    No Indexed Documents
                  </div>
                  <div>
                    Click <strong style={{ color: "var(--palette-white)" }}>+</strong> in the chat dock or visit Knowledge Base to ingest files and URLs into SIP.
                  </div>
                </div>
              )}
            </>
          )}

          {/* Retrieval Metrics Section */}
          <div className="metrics-section">
            <div className="metrics-title">Retrieval metrics</div>
            <div className="metrics-pills">
              <div className="metric-row">
                <span style={{ color: "var(--ivory-400)" }}>Latency</span>
                <span>
                  {evidenceState.latency !== undefined
                    ? `${evidenceState.latency.toFixed(1)}ms`
                    : "—"}
                </span>
              </div>
              <div className="metric-row">
                <span style={{ color: "var(--ivory-400)" }}>Strategy</span>
                <span>
                  {evidenceState.type === "direct_reasoning"
                    ? "Direct LLM"
                    : "Hybrid · Rerank"}
                </span>
              </div>
              <div className="metric-row">
                <span style={{ color: "var(--ivory-400)" }}>Chunks</span>
                <span>
                  {evidenceState.type === "query_evidence"
                    ? `${evidenceState.sources.length} active chunks`
                    : evidenceState.type === "direct_reasoning"
                    ? "0 chunks"
                    : `${liveDocuments.reduce((acc, d) => acc + (d.chunk_count || 0), 0)} indexed chunks`}
                </span>
              </div>
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}
