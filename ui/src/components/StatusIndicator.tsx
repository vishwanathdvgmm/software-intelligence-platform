import { LoadState } from '../types';

interface StatusIndicatorProps {
  state: LoadState;
  text?: string;
}

export function StatusIndicator({ state, text }: StatusIndicatorProps) {
  let dotClass = 'loading';
  let defaultText = 'Checking...';

  switch (state) {
    case 'loaded':
      dotClass = 'healthy';
      defaultText = 'Online';
      break;
    case 'error':
      dotClass = 'error';
      defaultText = 'Error';
      break;
    case 'unavailable':
      dotClass = 'error';
      defaultText = 'Unavailable';
      break;
  }

  return (
    <div className="status-badge" title={`System Status: ${state}`}>
      <div className={`status-dot ${dotClass}`} />
      <span>{text || defaultText}</span>
    </div>
  );
}
