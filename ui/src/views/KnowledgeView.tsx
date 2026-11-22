import { useState, useEffect, useCallback } from "react";
import { useApi } from "../hooks/useApi";
import { knowledgeApi, ingestApi } from "../api";
import { IngestJob } from "../types";

export function KnowledgeView() {
  const {
    data: stats,
    state,
    error,
    refetch: refetchStats,
  } = useApi(knowledgeApi.getStats);

  // Ingestion Form State
  const [url, setUrl] = useState("");
  const [softwareName, setSoftwareName] = useState("");
  const [versionTag, setVersionTag] = useState("latest");
  const [maxDepth, setMaxDepth] = useState(2);
  const [maxPages, setMaxPages] = useState(25);
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [submitMessage, setSubmitMessage] = useState<{
    type: "success" | "error";
    text: string;
  } | null>(null);

  // Ingestion Jobs State
  const [jobs, setJobs] = useState<IngestJob[]>([]);
  const [loadingJobs, setLoadingJobs] = useState(false);

  const fetchJobs = useCallback(async () => {
    try {
      setLoadingJobs(true);
      const data = await ingestApi.listJobs();
      setJobs(data);
      refetchStats();
    } catch {
      // Ingest jobs endpoint might be empty initially
    } finally {
      setLoadingJobs(false);
    }
  }, [refetchStats]);

  useEffect(() => {
    fetchJobs();
  }, [fetchJobs]);

  const handleTriggerIngest = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!url.trim() || !softwareName.trim() || isSubmitting) return;

    setIsSubmitting(true);
    setSubmitMessage(null);

    try {
      const resp = await ingestApi.triggerIngest({
        url: url.trim(),
        software_name: softwareName.trim(),
        version_tag: versionTag.trim() || "latest",
        max_depth: Number(maxDepth) || 2,
        max_pages: Number(maxPages) || 25,
      });

      setSubmitMessage({
        type: "success",
        text: `Ingestion job started! Job ID: ${resp.job_id} (${resp.status})`,
      });
      setUrl("");
      setSoftwareName("");
      await fetchJobs();
      refetchStats();
    } catch (err: unknown) {
      const msg =
        err instanceof Error ? err.message : "Failed to trigger ingestion job";
      setSubmitMessage({ type: "error", text: msg });
    } finally {
      setIsSubmitting(false);
    }
  };

  if (state === "loading") {
    return <div style={{ padding: "2rem" }}>Loading knowledge stats...</div>;
  }

  if (state === "error" || state === "unavailable") {
    return (
      <div style={{ padding: "2rem" }}>
        <h2 style={{ marginBottom: "1rem", color: "var(--text-error)" }}>
          Knowledge Base Unavailable
        </h2>
        <p>{error?.message || "Failed to connect to the knowledge backend."}</p>
        <button
          className="btn btn-secondary"
          onClick={refetchStats}
          style={{ marginTop: "1rem" }}
        >
          Retry
        </button>
      </div>
    );
  }

  return (
    <div
      style={{
        padding: "2rem",
        display: "flex",
        flexDirection: "column",
        gap: "2rem",
        maxWidth: "1200px",
      }}
    >
      <div>
        <h2 style={{ marginBottom: "0.5rem" }}>Knowledge Base Analytics</h2>
        <p style={{ color: "var(--text-secondary)", fontSize: "0.9rem" }}>
          Real-time synchronized index across PostgreSQL, Qdrant Vector DB, and
          BM25S Lexical Engine.
        </p>
      </div>

      {/* Analytics Cards */}
      <div
        style={{
          display: "grid",
          gridTemplateColumns: "repeat(auto-fit, minmax(220px, 1fr))",
          gap: "1.25rem",
        }}
      >
        <div className="card">
          <div
            style={{ color: "var(--text-secondary)", marginBottom: "0.5rem" }}
          >
            Total Documents
          </div>
          <div
            style={{
              fontSize: "2.25rem",
              fontWeight: 700,
              color: "var(--text-primary)",
            }}
          >
            {stats?.total_documents ?? 0}
          </div>
        </div>
        <div className="card">
          <div
            style={{ color: "var(--text-secondary)", marginBottom: "0.5rem" }}
          >
            Indexed Chunks
          </div>
          <div
            style={{
              fontSize: "2.25rem",
              fontWeight: 700,
              color: "var(--text-primary)",
            }}
          >
            {stats?.total_chunks ?? 0}
          </div>
        </div>
        <div className="card">
          <div
            style={{ color: "var(--text-secondary)", marginBottom: "0.5rem" }}
          >
            Vector Index Size (MB)
          </div>
          <div
            style={{
              fontSize: "2.25rem",
              fontWeight: 700,
              color: "var(--text-primary)",
            }}
          >
            {stats?.vector_index_size_mb ?? 0}
          </div>
        </div>
        <div className="card">
          <div
            style={{ color: "var(--text-secondary)", marginBottom: "0.5rem" }}
          >
            Last Sync
          </div>
          <div
            style={{
              fontSize: "1rem",
              fontWeight: 500,
              color: "var(--text-primary)",
              marginTop: "0.5rem",
            }}
          >
            {stats?.last_sync
              ? new Date(stats.last_sync).toLocaleString()
              : "Never"}
          </div>
        </div>
      </div>

      {/* URL Ingestion Form Card */}
      <div
        className="card"
        style={{ display: "flex", flexDirection: "column", gap: "1.25rem" }}
      >
        <div>
          <h3 style={{ fontSize: "1.2rem", marginBottom: "0.25rem" }}>
            Ingest Documentation URL
          </h3>
          <p style={{ color: "var(--text-secondary)", fontSize: "0.85rem" }}>
            Provide documentation root URL. SIP will crawl, clean, extract code,
            chunk, embed, and index into Qdrant &amp; BM25S.
          </p>
        </div>

        <form
          onSubmit={handleTriggerIngest}
          style={{
            display: "grid",
            gridTemplateColumns: "repeat(auto-fit, minmax(200px, 1fr))",
            gap: "1rem",
          }}
        >
          <div style={{ gridColumn: "span 2" }}>
            <label
              style={{
                display: "block",
                fontSize: "0.85rem",
                marginBottom: "0.4rem",
                color: "var(--text-secondary)",
              }}
            >
              Documentation Root URL *
            </label>
            <input
              type="url"
              required
              className="input-control"
              placeholder="e.g. https://fastapi.tiangolo.com"
              value={url}
              onChange={(e) => setUrl(e.target.value)}
              disabled={isSubmitting}
            />
          </div>

          <div>
            <label
              style={{
                display: "block",
                fontSize: "0.85rem",
                marginBottom: "0.4rem",
                color: "var(--text-secondary)",
              }}
            >
              Software Name *
            </label>
            <input
              type="text"
              required
              className="input-control"
              placeholder="e.g. FastAPI"
              value={softwareName}
              onChange={(e) => setSoftwareName(e.target.value)}
              disabled={isSubmitting}
            />
          </div>

          <div>
            <label
              style={{
                display: "block",
                fontSize: "0.85rem",
                marginBottom: "0.4rem",
                color: "var(--text-secondary)",
              }}
            >
              Version Tag
            </label>
            <input
              type="text"
              className="input-control"
              placeholder="latest"
              value={versionTag}
              onChange={(e) => setVersionTag(e.target.value)}
              disabled={isSubmitting}
            />
          </div>

          <div>
            <label
              style={{
                display: "block",
                fontSize: "0.85rem",
                marginBottom: "0.4rem",
                color: "var(--text-secondary)",
              }}
            >
              Max Crawl Depth
            </label>
            <input
              type="number"
              min={1}
              max={5}
              className="input-control"
              value={maxDepth}
              onChange={(e) => setMaxDepth(Number(e.target.value))}
              disabled={isSubmitting}
            />
          </div>

          <div>
            <label
              style={{
                display: "block",
                fontSize: "0.85rem",
                marginBottom: "0.4rem",
                color: "var(--text-secondary)",
              }}
            >
              Max Pages
            </label>
            <input
              type="number"
              min={1}
              max={200}
              className="input-control"
              value={maxPages}
              onChange={(e) => setMaxPages(Number(e.target.value))}
              disabled={isSubmitting}
            />
          </div>

          <div
            style={{
              gridColumn: "1 / -1",
              display: "flex",
              alignItems: "center",
              gap: "1rem",
              marginTop: "0.5rem",
            }}
          >
            <button
              type="submit"
              className="btn btn-primary"
              disabled={isSubmitting || !url.trim() || !softwareName.trim()}
              style={{ minWidth: "150px" }}
            >
              {isSubmitting ? "Starting Job..." : "Start Ingestion"}
            </button>
            {submitMessage && (
              <span
                style={{
                  fontSize: "0.85rem",
                  color:
                    submitMessage.type === "success"
                      ? "var(--sip-accent, #4ade80)"
                      : "var(--text-error, #f87171)",
                }}
              >
                {submitMessage.text}
              </span>
            )}
          </div>
        </form>
      </div>

      {/* Recent Ingestion Jobs Card */}
      <div
        className="card"
        style={{ display: "flex", flexDirection: "column", gap: "1rem" }}
      >
        <div
          style={{
            display: "flex",
            justifyContent: "space-between",
            alignItems: "center",
          }}
        >
          <div>
            <h3 style={{ fontSize: "1.2rem", marginBottom: "0.25rem" }}>
              Ingestion Activity
            </h3>
            <p style={{ color: "var(--text-secondary)", fontSize: "0.85rem" }}>
              Background jobs indexing documentation into the software
              intelligence pipeline.
            </p>
          </div>
          <button
            className="btn btn-secondary"
            onClick={fetchJobs}
            disabled={loadingJobs}
            style={{ fontSize: "0.85rem" }}
          >
            {loadingJobs ? "Refreshing..." : "Refresh"}
          </button>
        </div>

        {jobs.length === 0 ? (
          <div
            style={{
              padding: "1.5rem",
              textAlign: "center",
              color: "var(--text-muted)",
            }}
          >
            No ingestion jobs triggered yet. Ingest a documentation URL above to
            populate the knowledge base.
          </div>
        ) : (
          <div style={{ overflowX: "auto" }}>
            <table
              style={{
                width: "100%",
                borderCollapse: "collapse",
                textAlign: "left",
                fontSize: "0.85rem",
              }}
            >
              <thead>
                <tr
                  style={{
                    borderBottom: "1px solid var(--border-subtle)",
                    color: "var(--text-secondary)",
                  }}
                >
                  <th style={{ padding: "0.75rem" }}>Software</th>
                  <th style={{ padding: "0.75rem" }}>Target URL</th>
                  <th style={{ padding: "0.75rem" }}>Status</th>
                  <th style={{ padding: "0.75rem" }}>Pages</th>
                  <th style={{ padding: "0.75rem" }}>Chunks</th>
                  <th style={{ padding: "0.75rem" }}>Created</th>
                </tr>
              </thead>
              <tbody>
                {jobs.map((job) => (
                  <tr
                    key={job.job_id}
                    style={{ borderBottom: "1px solid var(--border-subtle)" }}
                  >
                    <td style={{ padding: "0.75rem", fontWeight: 600 }}>
                      {job.software_name} ({job.version_tag})
                    </td>
                    <td
                      style={{
                        padding: "0.75rem",
                        color: "var(--text-secondary)",
                        maxWidth: "280px",
                        overflow: "hidden",
                        textOverflow: "ellipsis",
                        whiteSpace: "nowrap",
                      }}
                    >
                      <a
                        href={job.url}
                        target="_blank"
                        rel="noreferrer"
                        style={{
                          color: "var(--sip-accent, #60a5fa)",
                          textDecoration: "none",
                        }}
                      >
                        {job.url}
                      </a>
                    </td>
                    <td style={{ padding: "0.75rem" }}>
                      <span
                        className="status-badge"
                        style={{
                          backgroundColor:
                            job.status === "completed"
                              ? "rgba(74, 222, 128, 0.15)"
                              : job.status === "running"
                                ? "rgba(96, 165, 250, 0.15)"
                                : job.status === "failed"
                                  ? "rgba(248, 113, 113, 0.15)"
                                  : "var(--bg-surface-elevated)",
                          color:
                            job.status === "completed"
                              ? "#4ade80"
                              : job.status === "running"
                                ? "#60a5fa"
                                : job.status === "failed"
                                  ? "#f87171"
                                  : "var(--text-primary)",
                        }}
                      >
                        {job.status}
                      </span>
                    </td>
                    <td style={{ padding: "0.75rem" }}>{job.pages_crawled}</td>
                    <td style={{ padding: "0.75rem" }}>{job.chunks_indexed}</td>
                    <td
                      style={{
                        padding: "0.75rem",
                        color: "var(--text-secondary)",
                      }}
                    >
                      {job.created_at || (job as any).started_at
                        ? new Date(
                            job.created_at || (job as any).started_at,
                          ).toLocaleTimeString()
                        : "Just now"}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </div>
  );
}
