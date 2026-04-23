import { useState } from 'react';
import { useHolistic } from './hooks/useHolistic';
import DashboardPage from './pages/DashboardPage';
import RecorderPage from './pages/RecorderPage';

export default function App() {
  const [page, setPage] = useState('recorder');
  const holistic = useHolistic();

  return (
    <div className="app">
      <header className="header">
        <h1 className="header-title">MediaPipe to OpenPose Converter</h1>
        <nav className="app-nav" aria-label="Main navigation">
          <button
            className={page === 'recorder' ? 'nav-button active' : 'nav-button'}
            onClick={() => setPage('recorder')}
          >
            Recorder
          </button>
          <button
            className={page === 'dashboard' ? 'nav-button active' : 'nav-button'}
            onClick={() => setPage('dashboard')}
          >
            Dashboard
          </button>
        </nav>
      </header>

      {page === 'recorder'
        ? <RecorderPage holistic={holistic} />
        : <DashboardPage holistic={holistic} />}
    </div>
  );
}
