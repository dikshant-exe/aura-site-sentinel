import { useCallback, useEffect, useState } from 'react';
import { Badge, Card, Empty } from './components';
import { defaultTarget, formatTime, hoursSince, loadDataset, NoData, parseRoute, STALE_HOURS } from './data';
import { applyTheme, getTheme, nextTheme } from './theme';
import { Landing } from './Landing';
import { Accessibility, Activity, AllFindings, Architecture, Compare, Guide, Diagnostics, Health, Overview, Performance, Reports, Visual } from './pages';
import type { Dataset } from './types';

const SECTIONS = [
  ['overview', 'Overview', Overview],
  ['guide', 'How to use', Guide],
  ['findings', 'All Findings', AllFindings],
  ['health', 'Website Health', Health],
  ['accessibility', 'Accessibility Intelligence', Accessibility],
  ['performance', 'Performance Analytics', Performance],
  ['visual', 'Visual Regression', Visual],
  ['diagnostics', 'AI Diagnostics', Diagnostics],
  ['reports', 'Historical Reports', Reports],
  ['activity', 'Activity Timeline', Activity],
  ['compare', 'Compare Runs', Compare],
  ['architecture', 'Architecture and Documentation', Architecture],
] as const;

type Load = { kind: 'loading' } | { kind: 'empty' } | { kind: 'error'; message: string } | { kind: 'ready'; data: Dataset };

const route = () => parseRoute(window.location.hash);

export function App() {
  const [state, setState] = useState<Load>({ kind: 'loading' });
  const [where, setWhere] = useState(route);
  const [theme, setTheme] = useState(getTheme);
  const section = where.name;
  const focus = where.params.get('f') ?? undefined;
  const [targetId, setTargetId] = useState('');

  const load = useCallback(() => {
    setState({ kind: 'loading' });
    loadDataset().then(
      (data) => setState({ kind: 'ready', data }),
      (error: unknown) => setState(error instanceof NoData ? { kind: 'empty' }
        : { kind: 'error', message: error instanceof Error ? error.message : String(error) }),
    );
  }, []);

  useEffect(load, [load]);
  useEffect(() => {
    const onHash = () => { setWhere(route()); if (!route().params.get('f')) window.scrollTo(0, 0); };
    const onKey = (e: KeyboardEvent) => {
      const tag = (e.target as HTMLElement | null)?.tagName ?? '';
      if (e.key !== '/' || e.ctrlKey || e.metaKey || /INPUT|TEXTAREA|SELECT/.test(tag)) return;
      e.preventDefault();
      window.location.hash = '#/findings';
      setTimeout(() => document.getElementById('finding-search')?.focus(), 80);
    };
    window.addEventListener('hashchange', onHash);
    window.addEventListener('keydown', onKey);
    return () => { window.removeEventListener('hashchange', onHash); window.removeEventListener('keydown', onKey); };
  }, []);

  const found = SECTIONS.find(([key]) => key === section);
  const current = found ?? SECTIONS[0];
  const [id, title, Page] = current;
  const data = state.kind === 'ready' ? state.data : null;
  const targets = data?.run.targets ?? [];
  const target = targets.find((t) => t.id === (targetId || defaultTarget(targets)));

  if (section === 'home') return <Landing />;

  let body;
  if (!found) body = <Card><Empty title="Page not found">There is no section called “{section}”. <a href="#/overview">Go to the overview</a>.</Empty></Card>;
  else if (id === 'guide') body = <Guide />;
  else if (id === 'architecture') body = <Architecture />;
  else if (state.kind === 'loading') body = <div className="skeleton" role="status"><span>Loading results…</span></div>;
  else if (state.kind === 'empty') body = <Card><Empty title="No test results published yet">Results appear after the first monitoring run completes.</Empty></Card>;
  else if (state.kind === 'error') body = (
    <Card><div role="alert"><Empty title="Results could not be loaded">{state.message}</Empty>
      <button type="button" className="primary" onClick={load}>Try again</button></div></Card>
  );
  else if (!data || !target) body = <Card><Empty title="No targets in the latest run" /></Card>;
  else if (target.state === 'skipped' && id !== 'reports' && id !== 'activity' && id !== 'findings')
    body = <Card><Empty title="This target was not tested in the latest run">{target.note}</Empty></Card>;
  else body = <Page data={data} target={target} focus={focus} />;

  return (
    <div className="shell">
      <a className="skip" href="#main" onClick={(e) => { e.preventDefault(); document.getElementById('main')?.focus(); }}>Skip to content</a>
      <aside>
        <a className="brand" href="#/"><img src="./icon.svg" alt="" width="34" height="34" /><span>AURA<small>Web quality &amp; repair intelligence</small></span></a>
        <nav aria-label="Sections">
          {SECTIONS.map(([key, name]) => <a key={key} href={`#/${key}`} aria-current={key === id ? 'page' : undefined}>{name}</a>)}
        </nav>
        <p className="legal"><a href="./privacy.html">Privacy</a> <a href="./terms.html">Terms</a> <a href="./accessibility.html">Accessibility</a></p>
      </aside>
      <main id="main" tabIndex={-1}>
        <header className="top">
          <div>
            <h1>{found ? title : 'Not found'}</h1>
            <p className="muted" data-aura-dynamic>{data ? `Last run ${formatTime(data.run.finished_at)}` : 'Autonomous website testing on GitHub Actions'}</p>
          </div>
          <button type="button" className="theme" onClick={() => { const n = nextTheme(theme); applyTheme(n); setTheme(n); }}
            aria-label={`Colour theme: ${theme}. Switch theme`}>Theme: {theme}</button>
          {targets.length > 0 && id !== 'architecture' && id !== 'findings' && id !== 'guide' && (
            <div className="targets" role="group" aria-label="Monitored target">
              {targets.map((t) => (
                <button key={t.id} type="button" aria-pressed={t.id === target?.id} onClick={() => setTargetId(t.id)}>
                  {t.name.replace(/ \(.*\)$/, '')} <Badge tone={t.kind === 'demo' ? 'demo' : 'good'}>{t.kind === 'demo' ? 'demo' : 'live'}</Badge>
                </button>
              ))}
            </div>
          )}
        </header>
        {target?.kind === 'demo' && id !== 'architecture' && (
          <p className="notice">Demonstration target: real measurements of fixture pages that contain deliberate faults.</p>
        )}
        {data && hoursSince(data.run.finished_at) > STALE_HOURS && (
          <p className="notice warn" role="status">
            These results are {Math.round(hoursSince(data.run.finished_at))} hours old. The daily run may have failed:{' '}
            <a href="https://github.com/dikshant-exe/aura-site-sentinel/actions/workflows/monitor.yml">check GitHub Actions</a>.
          </p>
        )}
        <div key={`${id}-${target?.id}`} className="page">{body}</div>
      </main>
    </div>
  );
}
