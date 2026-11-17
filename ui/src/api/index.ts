import { apiClient } from './client';
import { HealthStatus, KnowledgeStats, ChatRequest, ChatResponse } from '../types';

export const systemApi = {
  getHealth: () => apiClient.get<HealthStatus>('/health'),
};

export const knowledgeApi = {
  getStats: () => apiClient.get<KnowledgeStats>('/knowledge/stats'),
};

export const chatApi = {
  sendMessage: (request: ChatRequest) => apiClient.post<ChatResponse>('/chat', request),
  
  // Example stub for streaming
  streamMessage: async (request: ChatRequest, onChunk: (chunk: string) => void): Promise<void> => {
    // In a real implementation this would use Server-Sent Events (EventSource) or fetch streams
    // For M7, we ensure the UI can handle the streaming state even if simulated here or through a real endpoint.
    const res = await fetch('http://127.0.0.1:8000/api/chat/stream', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(request),
    });
    
    if (!res.ok) {
      throw new Error(`Stream failed: ${res.statusText}`);
    }
    
    const reader = res.body?.getReader();
    const decoder = new TextDecoder();
    
    if (!reader) throw new Error("No readable stream");
    
    while (true) {
      const { done, value } = await reader.read();
      if (done) break;
      const text = decoder.decode(value);
      // Process simple SSE
      const lines = text.split('\n');
      for (const line of lines) {
        if (line.startsWith('data: ')) {
          try {
            const data = JSON.parse(line.slice(6));
            if (data.content) onChunk(data.content);
          } catch (e) {
            // ignore parse errors on partial chunks for now
          }
        }
      }
    }
  }
};
