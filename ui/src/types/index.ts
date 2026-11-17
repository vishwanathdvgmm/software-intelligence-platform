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

// UI State Types
export type LoadState = 'initial' | 'loading' | 'loaded' | 'error' | 'unavailable';
export type ActionState = 'idle' | 'submitting' | 'streaming' | 'success' | 'error' | 'cancelled';

export interface ChatMessage {
  id: string;
  role: 'user' | 'agent' | 'system';
  content: string;
  sources?: string[];
  latency_ms?: number;
  isStreaming?: boolean;
}
