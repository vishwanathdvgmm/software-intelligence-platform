import { render, screen, fireEvent } from '@testing-library/react';
import { describe, it, expect, vi } from 'vitest';
import App from '../App';

// Mock the API hooks
vi.mock('../hooks/useApi', () => ({
  useApi: vi.fn().mockReturnValue({
    data: { status: 'healthy', version: '1.0.0' },
    state: 'loaded',
    error: null,
    refetch: vi.fn(),
  }),
}));

vi.mock('../hooks/useChat', () => ({
  useChat: vi.fn().mockReturnValue({
    messages: [
      { id: '1', role: 'agent', content: 'Hello. How can I assist?' }
    ],
    state: 'idle',
    error: null,
    sendMessage: vi.fn(),
  }),
}));

describe('App', () => {
  it('renders the AppShell and Navigation', () => {
    render(<App />);
    expect(screen.getByText('SIP Workspace')).toBeInTheDocument();
    expect(screen.getByText('Chat & Retrieval')).toBeInTheDocument();
    expect(screen.getByText('Knowledge Base')).toBeInTheDocument();
    expect(screen.getByText('Settings')).toBeInTheDocument();
  });

  it('renders ChatView by default', () => {
    render(<App />);
    expect(screen.getByText('Querying Knowledge Workspace')).toBeInTheDocument();
    expect(screen.getByText('Hello. How can I assist?')).toBeInTheDocument();
  });

  it('switches to Knowledge Base view', () => {
    render(<App />);
    fireEvent.click(screen.getByText('Knowledge Base'));
    expect(screen.getByText('Knowledge Base Management')).toBeInTheDocument();
    expect(screen.getByText('Knowledge Base Analytics')).toBeInTheDocument();
  });

  it('switches to Settings view', () => {
    render(<App />);
    fireEvent.click(screen.getByText('Settings'));
    expect(screen.getAllByText('System Configuration')[0]).toBeInTheDocument();
    expect(screen.getByText('Network Architecture')).toBeInTheDocument();
  });
});
