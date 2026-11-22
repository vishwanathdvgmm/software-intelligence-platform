// API Types
export interface HealthStatus {
  status: string;
  version: string;
}

export interface KnowledgeStats {
  total_documents: number;
  total_chunks: number;
  vector_index_size_mb: number;
  last_sync: string;
}

export interface IngestRequest {
  url: string;
  software_name: string;
  version_tag?: string;
  expert_id?: string | null;
  max_depth?: number;
  max_pages?: number;
}

export interface IngestResponse {
  job_id: string;
  status: string;
  url: string;
}

export interface IngestJob {
  job_id: string;
  url: string;
  software_name: string;
  version_tag: string;
  expert_id?: string | null;
  status: "pending" | "running" | "completed" | "failed";
  pages_crawled: number;
  chunks_indexed: number;
  error_message?: string | null;
  created_at: string;
  completed_at?: string | null;
}

export interface Expert {
  id: string;
  name: string;
  slug: string;
  description: string;
  status: "draft" | "validating" | "active" | "deprecated" | "archived";
  config?: {
    system_prompt?: string;
    confidence_threshold?: number;
    max_iterations?: number;
    max_tool_calls?: number;
    [key: string]: unknown;
  };
  config_version?: number;
  created_at?: string | null;
  updated_at?: string | null;
}

export interface ChatRequest {
  query: string;
  expert_id?: string;
}

export interface ChatResponse {
  reply: string;
  latency_ms: number;
  sources: string[];
  pipeline_diagnostics: Record<string, unknown>;
}

export interface DocumentItem {
  id: string;
  title: string;
  url: string;
  document_type: string;
  file_size_bytes: number;
  chunk_count: number;
  status: string;
}

// UI State Types
export type LoadState =
  | "initial"
  | "loading"
  | "loaded"
  | "error"
  | "unavailable";
export type ActionState =
  | "idle"
  | "submitting"
  | "streaming"
  | "success"
  | "error"
  | "cancelled";

export interface ChatMessage {
  id: string;
  role: "user" | "agent" | "system";
  content: string;
  sources?: string[];
  latency_ms?: number;
  isStreaming?: boolean;
}
