import { useApi } from '../hooks/useApi';
import { knowledgeApi } from '../api';

export function KnowledgeView() {
  const { data: stats, state, error, refetch } = useApi(knowledgeApi.getStats);

  if (state === 'loading') {
    return <div style={{ padding: '2rem' }}>Loading knowledge stats...</div>;
  }

  if (state === 'error' || state === 'unavailable') {
    return (
      <div style={{ padding: '2rem' }}>
        <h2 style={{ marginBottom: '1rem', color: 'var(--text-error)' }}>Knowledge Base Unavailable</h2>
        <p>{error?.message || 'Failed to connect to the knowledge backend.'}</p>
        <button className="btn btn-secondary" onClick={refetch} style={{ marginTop: '1rem' }}>Retry</button>
      </div>
    );
  }

  return (
    <div style={{ padding: '2rem' }}>
      <h2 style={{ marginBottom: '1.5rem' }}>Knowledge Base Analytics</h2>
      
      <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(240px, 1fr))', gap: '1.5rem' }}>
        <div className="card">
          <div style={{ color: 'var(--text-secondary)', marginBottom: '0.5rem' }}>Total Documents</div>
          <div style={{ fontSize: '2.5rem', fontWeight: 700, color: 'var(--text-primary)' }}>
            {stats?.total_documents ?? 0}
          </div>
        </div>
        <div className="card">
          <div style={{ color: 'var(--text-secondary)', marginBottom: '0.5rem' }}>Indexed Chunks</div>
          <div style={{ fontSize: '2.5rem', fontWeight: 700, color: 'var(--text-primary)' }}>
            {stats?.total_chunks ?? 0}
          </div>
        </div>
        <div className="card">
          <div style={{ color: 'var(--text-secondary)', marginBottom: '0.5rem' }}>Vector Index Size (MB)</div>
          <div style={{ fontSize: '2.5rem', fontWeight: 700, color: 'var(--text-primary)' }}>
            {stats?.vector_index_size_mb ?? 0}
          </div>
        </div>
        <div className="card">
          <div style={{ color: 'var(--text-secondary)', marginBottom: '0.5rem' }}>Last Sync</div>
          <div style={{ fontSize: '1.25rem', fontWeight: 500, color: 'var(--text-primary)', marginTop: '1rem' }}>
            {stats?.last_sync ? new Date(stats.last_sync).toLocaleString() : 'Never'}
          </div>
        </div>
      </div>
    </div>
  );
}
