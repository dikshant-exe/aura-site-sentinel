import { Component, type ReactNode } from 'react';

export class ErrorBoundary extends Component<{ children: ReactNode }, { failed: boolean }> {
  override state = { failed: false };

  static getDerivedStateFromError() {
    return { failed: true };
  }

  override render() {
    if (!this.state.failed) return this.props.children;
    return (
      <main className="crash" role="alert">
        <h1>Something went wrong</h1>
        <p>The dashboard could not display this page. Stored test results are not affected.</p>
        <button type="button" onClick={() => { window.location.hash = ''; window.location.reload(); }}>
          Reload overview
        </button>
      </main>
    );
  }
}
