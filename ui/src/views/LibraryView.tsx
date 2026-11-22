import { useState, useEffect, useCallback } from "react";
import { documentApi } from "../api";
import { DocumentItem } from "../types";

export function LibraryView() {
  const [documents, setDocuments] = useState<DocumentItem[]>([]);
  const [loading, setLoading] = useState(false);
  const [search, setSearch] = useState("");

  const fetchDocuments = useCallback(async () => {
    try {
      setLoading(true);
      const data = await documentApi.listDocuments();
      setDocuments(data);
    } catch {
      // Offline fallback
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    fetchDocuments();
  }, [fetchDocuments]);

  const filteredDocs = documents.filter((doc) =>
    doc.title.toLowerCase().includes(search.toLowerCase()) ||
    doc.url.toLowerCase().includes(search.toLowerCase())
  );

  const formatSize = (bytes: number) => {
    if (!bytes || bytes === 0) return "—";
    if (bytes < 1024) return `${bytes} B`;
    if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
    return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
  };

  return (
    <div className="view-panel-container">
      <div
        style={{
          display: "flex",
          alignItems: "center",
          justifyContent: "space-between",
          marginBottom: "1.5rem",
          flexWrap: "wrap",
          gap: "1rem",
        }}
      >
        <div>
          <h2 style={{ fontSize: "1.3rem", fontWeight: 700, margin: 0, color: "var(--palette-white)" }}>
            Document Library
          </h2>
          <div style={{ fontSize: "0.82rem", color: "var(--ivory-400)", marginTop: "0.25rem" }}>
            Indexed documents &amp; persistent knowledge storage
          </div>
        </div>
        <button
          type="button"
          onClick={fetchDocuments}
          disabled={loading}
          className="btn btn-secondary"
          style={{ fontSize: "0.8rem", padding: "0.35rem 0.85rem" }}
        >
          {loading ? "Refreshing..." : "Refresh"}
        </button>
      </div>

      <div style={{ marginBottom: "1.25rem" }}>
        <input
          type="text"
          value={search}
          onChange={(e) => setSearch(e.target.value)}
          placeholder="Filter documents by name or URL..."
          className="input-control"
          style={{
            maxWidth: "380px",
            fontSize: "0.85rem",
            padding: "0.45rem 0.85rem",
          }}
        />
      </div>

      <div style={{ overflowX: "auto" }}>
        <table className="data-table">
          <thead>
            <tr>
              <th>Filename / Title</th>
              <th>Type</th>
              <th>Size</th>
              <th>Indexed Chunks</th>
              <th>Status</th>
            </tr>
          </thead>
          <tbody>
            {loading && documents.length === 0 ? (
              <tr>
                <td colSpan={5} style={{ textAlign: "center", padding: "2rem", color: "var(--ivory-400)" }}>
                  Loading indexed records...
                </td>
              </tr>
            ) : filteredDocs.length === 0 ? (
              <tr>
                <td colSpan={5} style={{ textAlign: "center", padding: "2.5rem", color: "var(--ivory-400)" }}>
                  {search ? "No matching documents found." : "No documents indexed yet. Use the '+' button in Chat or Knowledge Base to ingest files."}
                </td>
              </tr>
            ) : (
              filteredDocs.map((doc) => (
                <tr key={doc.id}>
                  <td style={{ fontWeight: 500, color: "var(--palette-white)" }}>
                    {doc.title}
                    {doc.url && doc.url.startsWith("http") && (
                      <div style={{ fontSize: "0.75rem", color: "var(--ivory-400)", fontFamily: "monospace" }}>
                        {doc.url}
                      </div>
                    )}
                  </td>
                  <td style={{ textTransform: "uppercase", fontSize: "0.75rem", color: "var(--ivory-400)" }}>
                    {doc.document_type || "file"}
                  </td>
                  <td style={{ fontSize: "0.82rem", color: "var(--palette-cream)" }}>
                    {formatSize(doc.file_size_bytes)}
                  </td>
                  <td style={{ fontSize: "0.85rem", color: "var(--palette-cream)", fontWeight: 600 }}>
                    {doc.chunk_count} chunks
                  </td>
                  <td>
                    <span
                      style={{
                        display: "inline-block",
                        padding: "0.15rem 0.55rem",
                        borderRadius: "var(--radius-full)",
                        fontSize: "0.72rem",
                        fontWeight: 600,
                        backgroundColor: "var(--badge-online-bg)",
                        color: "var(--badge-online-text)",
                        border: "1px solid var(--badge-online-border)",
                      }}
                    >
                      indexed
                    </span>
                  </td>
                </tr>
              ))
            )}
          </tbody>
        </table>
      </div>
    </div>
  );
}
