import "@testing-library/jest-dom/vitest";
import { render, screen, fireEvent } from "@testing-library/react";
import { describe, it, expect, vi } from "vitest";
import App from "../App";

// Mock the API hooks and clients
vi.mock("../api", () => ({
  expertApi: {
    listExperts: vi.fn().mockResolvedValue([]),
    getExpert: vi.fn().mockResolvedValue(null),
  },
  ingestApi: {
    listJobs: vi.fn().mockResolvedValue([]),
    triggerIngest: vi
      .fn()
      .mockResolvedValue({ job_id: "123", status: "pending", url: "" }),
  },
  knowledgeApi: {
    getStats: vi.fn().mockResolvedValue({
      total_documents: 10,
      total_chunks: 50,
      vector_index_size_mb: 2.5,
      last_sync: new Date().toISOString(),
    }),
  },
  systemApi: {
    getHealth: vi
      .fn()
      .mockResolvedValue({ status: "healthy", version: "1.0.0" }),
  },
  documentApi: {
    listDocuments: vi.fn().mockResolvedValue([
      {
        id: "doc-1",
        title: "system_architecture.md",
        url: "file://system_architecture.md",
        document_type: "file",
        file_size_bytes: 4096,
        chunk_count: 8,
        status: "indexed",
      },
    ]),
    uploadDocument: vi.fn().mockResolvedValue({
      document_id: "doc-2",
      title: "test.md",
      chunks_indexed: 5,
      status: "indexed",
    }),
  },
}));

vi.mock("../hooks/useApi", () => ({
  useApi: vi.fn().mockReturnValue({
    data: {
      status: "healthy",
      version: "1.0.0",
      total_documents: 10,
      total_chunks: 50,
      vector_index_size_mb: 2.5,
      last_sync: "2026-01-01",
    },
    state: "loaded",
    error: null,
    refetch: vi.fn(),
  }),
}));

vi.mock("../hooks/useChat", () => ({
  useChat: vi.fn().mockReturnValue({
    messages: [{ id: "1", role: "agent", content: "Hello. How can I assist?" }],
    state: "idle",
    error: null,
    sendMessage: vi.fn(),
    clearMessages: vi.fn(),
  }),
}));

vi.mock("../components/MarkdownRenderer", () => ({
  MarkdownRenderer: ({ content }: { content: string }) => (
    <div className="markdown-content">{content}</div>
  ),
}));

describe("App", () => {
  it("renders the AppShell and Navigation", () => {
    render(<App />);
    expect(screen.getByText("SIP Workspace")).toBeInTheDocument();
    expect(screen.getByText("Chat & Retrieval")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /Library/i })).toBeInTheDocument();
    expect(screen.getByText("Knowledge Base")).toBeInTheDocument();
    expect(screen.getByText("Settings")).toBeInTheDocument();
  });

  it("switches to Library view", () => {
    render(<App />);
    fireEvent.click(screen.getByRole("button", { name: /Library/i }));
    expect(screen.getByText("Indexed Document Library")).toBeInTheDocument();
  });

  it("renders ChatView by default", () => {
    render(<App />);
    expect(
      screen.getByText("Querying Knowledge Workspace"),
    ).toBeInTheDocument();
    expect(screen.getByText("Hello. How can I assist?")).toBeInTheDocument();
  });

  it("switches to Knowledge Base view", () => {
    render(<App />);
    fireEvent.click(screen.getByText("Knowledge Base"));
    expect(screen.getByText("Knowledge Base Management")).toBeInTheDocument();
    expect(screen.getByText("Knowledge Base Analytics")).toBeInTheDocument();
  });

  it("switches to Settings view", () => {
    render(<App />);
    fireEvent.click(screen.getByText("Settings"));
    expect(screen.getAllByText("System Configuration")[0]).toBeInTheDocument();
    expect(screen.getByText("Network Architecture")).toBeInTheDocument();
  });
});
