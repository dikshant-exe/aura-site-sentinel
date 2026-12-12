import { LineChart, Ring } from './charts';
import { Badge, Card, Empty, FindingItem, FindingList, Stat } from './components';
import { useEffect, useMemo, useState } from 'react';
import { friendlyAiReason, buildTargetConfig, bySeverity, diffRuns, formatTime, imagePath, loadRun, matches, safeExternal, SEVERITIES, toCsv } from './data';
import type { RunDiff } from './data';
import type { Dataset, IndexEntry, TargetRun, TargetSummary } from './types';

export interface PageProps { data: Dataset; target: TargetRun; focus?: string }

const GLOSSARY: Record<string, string> = {
  critical: 'Breaks the site or a key feature for visitors. Fix first.',
  serious: 'Blocks or badly hurts some visitors. Fix soon.',
  moderate: 'Noticeable problem with a workaround.',
  minor: 'Small issue or best-practice gap.',
};

export function AllFindings({ data, focus }: PageProps) {
  const [query, setQuery] = useState('');
  const [severity, setSeverity] = useState('all');
  const [category, setCategory] = useState('all');
  const [status, setStatus] = useState('all');
  const all = useMemo(() => data.run.targets.flatMap((t) => bySeverity(t.findings).map((f) => ({ t, f }))), [data]);
  const shown = all.filter(({ f }) =>
    (severity === 'all' || f.severity === severity) && (category === 'all' || f.category === category) &&
    (status === 'all' || f.status === status) && matches(f, query));
  useEffect(() => {
    if (focus) document.getElementById(`f-${focus}`)?.scrollIntoView({ block: 'center' });
  }, [focus, all.length]);
  const download = () => {
    const link = document.createElement('a');
    link.href = URL.createObjectURL(new Blob([toCsv(shown.map((x) => x.f))], { type: 'text/csv' }));
    link.download = 'aura-findings.csv';
    link.click();
    URL.revokeObjectURL(link.href);
  };
  const select = (label: string, value: string, set: (v: string) => void, options: string[]) => (
    <label>{label}
      <select value={value} onChange={(e) => set(e.target.value)}>
        {['all', ...options].map((o) => <option key={o} value={o}>{o}</option>)}
      </select>
    </label>
  );
  return (
    <>
      <Card title="Search every finding">
        <div className="tools">
          <input id="finding-search" type="search" value={query} onChange={(e) => setQuery(e.target.value)}
            placeholder="Search by title, page or rule (press / anywhere)" aria-label="Search findings" />
          <button type="button" onClick={download} disabled={!shown.length}>Download CSV</button>
        </div>
        <div className="tools selects">
          {select('Severity', severity, setSeverity, [...SEVERITIES])}
          {select('Category', category, setCategory, ['health', 'accessibility', 'performance', 'security', 'seo', 'trust'])}
          {select('Status', status, setStatus, ['new', 'persistent', 'recurring'])}
        </div>
        <p className="muted" role="status">{shown.length} of {all.length} findings across all targets</p>
        {shown.length ? shown.map(({ t, f }) => (
          <div key={f.id}>
            <small className="muted">{t.name}</small>
            <FindingItem finding={f} open={f.id === focus} />
          </div>
        )) : <Empty title={all.length ? 'No findings match these filters' : 'No open findings'}>
          {all.length ? 'Try clearing the search or filters.' : 'All checks that ran came back clean.'}</Empty>}
      </Card>
      <Card title="What the severities mean">
        <dl className="facts">{SEVERITIES.map((s) => <div key={s} style={{ display: 'contents' }}><dt><Badge tone={s}>{s}</Badge></dt><dd>{GLOSSARY[s]}</dd></div>)}</dl>
        <p className="muted">Severity comes from the testing tool or fixed rules. AI may suggest a different estimate, shown separately.</p>
      </Card>
    </>
  );
}

function AddSite() {
  const [name, setName] = useState('');
  const [url, setUrl] = useState('');
  const [pages, setPages] = useState(6);
  const [allowed, setAllowed] = useState(false);
  const [copied, setCopied] = useState(false);
  const result = url ? buildTargetConfig(name, url, pages) : null;
  const copy = async () => {
    if (!result?.ok) return;
    try {
      await navigator.clipboard.writeText(result.json);
      setCopied(true);
      setTimeout(() => setCopied(false), 2000);
    } catch {
      /* the text stays selectable on screen */
    }
  };
  return (
    <Card title="Add your website">
      <p>Fill this in to get the configuration block. Nothing is sent anywhere; it is built in your browser.</p>
      <div className="form">
        <label>Site name<input value={name} onChange={(e) => setName(e.target.value)} placeholder="My shop" /></label>
        <label>Address<input value={url} onChange={(e) => setUrl(e.target.value)} placeholder="https://example.com/" inputMode="url" /></label>
        <label>Pages to test<input type="number" min={1} max={30} value={pages} onChange={(e) => setPages(Number(e.target.value))} /></label>
        <label className="check"><input type="checkbox" checked={allowed} onChange={(e) => setAllowed(e.target.checked)} />
          I own this website or have permission to test it</label>
      </div>
      {result && !result.ok && <p role="alert" className="error">{result.error}</p>}
      {result?.ok && allowed && (
        <>
          <pre tabIndex={0}>{result.json}</pre>
          <button type="button" onClick={copy}>{copied ? 'Copied' : 'Copy'}</button>
          <ol>
            <li>Fork the repository on GitHub and open <code>config/aura.json</code>.</li>
            <li>Paste this block into the <code>targets</code> list and save.</li>
            <li>Enable GitHub Pages (Source: GitHub Actions) and run <b>Monitor and publish</b>.</li>
          </ol>
        </>
      )}
      {result?.ok && !allowed && <p className="muted">Confirm permission to see the configuration.</p>}
    </Card>
  );
}

const COLORS = ['#a99cff', '#4fd6c0', '#ff9f5a', '#8fb4ff'];
const CATEGORIES = ['performance', 'accessibility', 'best-practices', 'seo'];

function series(history: IndexEntry[], id: string) {
  const points = history.flatMap((e) => {
    const t = e.targets.find((x) => x.id === id && x.state === 'scanned');
    return t ? [{ entry: e, t }] : [];
  });
  return {
    labels: points.map((p) => formatTime(p.entry.finished_at).slice(0, 6)),
    pick: (fn: (t: TargetSummary) => number | null) => points.map((p) => fn(p.t)),
  };
}

export function Overview({ data, target }: PageProps) {
  const h = series(data.history, target.id);
  const count = (s: string) => target.findings.filter((f) => f.status === s).length;
  return (
    <>
      <dl className="stats">
        <Stat label="Open findings" value={target.findings.length} />
        <Stat label="Critical" value={target.findings.filter((f) => f.severity === 'critical').length} />
        <Stat label="New this run" value={count('new')} />
        <Stat label="Resolved this run" value={target.resolved.length} />
        <Stat label="Pages responding" value={`${target.pages.filter((p) => p.ok).length}/${target.pages.length}`} />
      </dl>
      <div className="split">
        <Card title="Open findings over time">
          <LineChart title="Open findings by severity" labels={h.labels}
            series={SEVERITIES.map((s, i) => ({ name: s, color: ['#ff6b81', '#ff9f5a', '#f2cc60', '#8fb4ff'][i] ?? '#8fb4ff',
              values: h.pick((t) => t.counts[s]) }))} />
        </Card>
        <Card title="Latest run">
          <dl className="facts" data-aura-dynamic>
            <dt>Finished</dt><dd>{formatTime(data.run.finished_at)}</dd>
            <dt>Trigger</dt><dd>{data.run.trigger}</dd>
            <dt>Commit</dt><dd>{data.run.commit || '—'}</dd>
            <dt>AI diagnosis</dt><dd>{data.run.ai.status}{data.run.ai.reason ? ` — ${data.run.ai.reason}` : ''}</dd>
            <dt>Target</dt><dd>{target.base_url}</dd>
            {(target.suppressed ?? 0) > 0 && <><dt>Accepted</dt><dd>{target.suppressed} known limit(s) ignored by configuration</dd></>}
          </dl>
          {safeExternal(data.run.run_url) && <a href={data.run.run_url}>View workflow run</a>}
        </Card>
      </div>
      <Card title="Most urgent">
        {target.findings.length
          ? bySeverity(target.findings).slice(0, 5).map((f) => <FindingItem key={f.id} finding={f} />)
          : <Empty title="No open findings">All checks that ran came back clean.</Empty>}
      </Card>
    </>
  );
}

export function Health({ target }: PageProps) {
  const tls = target.tls;
  return (
    <>
      <Card title="Pages">
        <div className="scroll" tabIndex={0} role="region" aria-label="Tested pages">
          <table>
            <thead><tr><th>Page</th><th>Result</th><th>HTTP</th><th>Load</th><th>Links checked</th></tr></thead>
            <tbody data-aura-dynamic>
              {target.pages.map((p) => (
                <tr key={p.path}>
                  <td>{p.path}<small>{p.title || p.error}</small></td>
                  <td><Badge tone={p.ok ? 'good' : 'critical'}>{p.ok ? 'loaded' : 'failed'}</Badge></td>
                  <td>{p.http_status ?? '—'}</td>
                  <td>{p.load_ms === null ? '—' : `${p.load_ms} ms`}</td>
                  <td>{p.links_checked}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </Card>
      <Card title="TLS certificate">
        {!tls.applicable ? <p className="muted">Not applicable: this target is not served over HTTPS.</p>
          : tls.valid === null ? <p>Could not be determined ({tls.error}).</p>
          : tls.valid ? <p data-aura-dynamic><Badge tone="good">valid</Badge> {tls.host} · {tls.issuer} · expires {formatTime(tls.expires_at)} ({tls.days_remaining} days)</p>
          : <p><Badge tone="critical">invalid</Badge> {tls.error}</p>}
      </Card>
      <Card title="Health and security findings">
        <FindingList findings={target.findings.filter((f) => f.category === 'health' || f.category === 'security' || f.category === 'trust')}
          empty="No availability, console, network, link, rendering or certificate problems were observed." />
      </Card>
      {(target.third_parties?.length ?? 0) > 0 && (
        <Card title="Third-party services">
          <p className="muted">Hosts this website loads resources from. Trackers are matched against a short built-in list.</p>
          <ul>{target.third_parties?.map((d) => (
            <li key={d.host}><code>{d.host}</code> <Badge tone={d.tracker ? 'moderate' : 'plain'}>{d.tracker ? 'tracker' : 'service'}</Badge> on {d.pages.length} page(s)</li>
          ))}</ul>
        </Card>
      )}
      {target.errors.length > 0 && (
        <Card title="Checks that could not run"><ul>{target.errors.map((e, i) => <li key={i}>{e}</li>)}</ul></Card>
      )}
    </>
  );
}

export function Accessibility({ data, target }: PageProps) {
  const found = target.findings.filter((f) => f.category === 'accessibility');
  const h = series(data.history, target.id);
  return (
    <>
      <dl className="stats">
        {SEVERITIES.map((s) => <Stat key={s} label={`${s} rules failing`} value={found.filter((f) => f.severity === s).length} />)}
      </dl>
      <Card title="Accessibility findings over time">
        <LineChart title="Accessibility findings" labels={h.labels}
          series={[{ name: 'open findings', color: '#4fd6c0', values: h.pick((t) => t.by_category.accessibility) }]} />
        <p className="muted">axe-core plus keyboard traversal. Automated testing finds only part of all accessibility barriers.</p>
      </Card>
      <Card title="Violations">
        <FindingList findings={found} empty="axe-core and keyboard checks reported no violations." />
      </Card>
    </>
  );
}

export function Performance({ data, target }: PageProps) {
  const h = series(data.history, target.id);
  return (
    <>
      {target.lighthouse.length === 0 && <Card><Empty title="No Lighthouse measurement in this run" /></Card>}
      {target.lighthouse.map((r) => (
        <Card key={r.page} title={`Lighthouse ${r.page}`} aside={<small>mobile · v{r.version}</small>}>
          {r.error ? <p>Measurement failed: {r.error}</p> : (
            <div data-aura-dynamic>
              <div className="rings">{CATEGORIES.map((c) => <Ring key={c} label={c} value={r.scores[c]} />)}</div>
              <dl className="stats">
                {([['LCP', 'lcp_ms', ' ms'], ['CLS', 'cls', ''], ['TBT', 'tbt_ms', ' ms'], ['FCP', 'fcp_ms', ' ms']] as const).map(([name, key, unit]) => {
                  const v = r.metrics[key];
                  return <Stat key={key} label={name} value={v == null ? '—' : `${key === 'cls' ? v : Math.round(v)}${unit}`} />;
                })}
              </dl>
            </div>
          )}
        </Card>
      ))}
      <Card title="Score history (average of measured pages)">
        <LineChart title="Lighthouse scores" max={100} labels={h.labels}
          series={CATEGORIES.map((c, i) => ({ name: c, color: COLORS[i] ?? '#a99cff', values: h.pick((t) => t.scores[c] ?? null) }))} />
        <p className="muted">Lab measurements on a CI runner vary between runs. A regression needs a drop of 10 or more points against the recent median.</p>
      </Card>
      <Card title="Performance and SEO findings">
        <FindingList findings={target.findings.filter((f) => f.category === 'performance' || f.category === 'seo')}
          empty="No metric crossed its threshold, no regression was detected and the SEO checks passed." />
      </Card>
    </>
  );
}

export function Visual({ target }: PageProps) {
  if (!target.visual.length) return <Card><Empty title="No screenshots in this run" /></Card>;
  return (
    <>
      <p className="muted">Each screenshot is compared with the previous run. Differences are observations to review, not confirmed defects.</p>
      <div className="gallery">
        {target.visual.map((v) => (
          <Card key={`${v.page}-${v.viewport}`} title={`${v.page} · ${v.viewport}`}
            aside={<Badge tone={v.status === 'changed' ? 'moderate' : v.status === 'error' ? 'critical' : 'plain'}>{v.status}</Badge>}>
            {v.diff_ratio !== null && <p>{(v.diff_ratio * 100).toFixed(2)}% of pixels differ</p>}
            {v.note && <p className="muted">{v.note}</p>}
            <div className="shots" data-aura-dynamic>
              {([['Previous', v.previous], ['Current', v.current], ['Difference', v.diff]] as const).map(([name, path]) => {
                const src = imagePath(path);
                return src ? (
                  <a key={name} href={src}><img src={src} loading="lazy" alt={`${name} ${v.viewport} screenshot of ${v.page}`} /><span>{name}</span></a>
                ) : null;
              })}
            </div>
          </Card>
        ))}
      </div>
    </>
  );
}

export function Diagnostics({ data, target }: PageProps) {
  const diagnosed = bySeverity(target.findings).filter((f) => f.diagnosis?.status === 'ok');
  const ai = data.run.ai;
  return (
    <>
      <Card title="Z.ai GLM diagnosis" aside={<Badge tone={ai.status === 'ok' ? 'good' : 'moderate'}>{ai.status}</Badge>}>
        <p data-aura-dynamic>
          {ai.status === 'ok' || ai.status === 'partial'
            ? `Model ${ai.model}: ${ai.calls} call(s), ${ai.diagnosed} new diagnosis(es), ${ai.cached} reused.${ai.tokens_in ? ` ${ai.tokens_in} input / ${ai.tokens_out ?? 0} output tokens.` : ''}`
            : 'AI diagnosis did not run. All test measurements are unaffected.'}
        </p>
        {ai.reason && <p className="muted" data-aura-dynamic>{friendlyAiReason(ai.reason)}</p>}
        <p className="muted">The model only sees recorded evidence, must cite it, and its text is always shown separately from measurements.</p>
      </Card>
      <Card title="Diagnosed findings">
        {diagnosed.length ? diagnosed.map((f, i) => <FindingItem key={f.id} finding={f} open={i === 0} />)
          : <Empty title="No AI diagnoses yet">Set the ZAI_API_KEY repository secret to enable them. Rule-based repair advice is on every finding.</Empty>}
      </Card>
    </>
  );
}

export function Reports({ data, target }: PageProps) {
  const rows = [...data.history].reverse().flatMap((e) => {
    const t = e.targets.find((x) => x.id === target.id);
    return t ? [{ e, t }] : [];
  });
  if (!rows.length) return <Card><Empty title="No history for this target" /></Card>;
  return (
    <Card title="Stored runs" aside={<a href="./data/latest.json" download="aura-latest-run.json">Download latest run (JSON)</a>}>
      <div className="scroll" tabIndex={0} role="region" aria-label="Stored runs">
        <table>
          <thead><tr><th>Run</th><th>Open</th><th>Critical</th><th>New</th><th>Resolved</th><th>Perf.</th><th>AI</th><th>Report</th></tr></thead>
          <tbody data-aura-dynamic>
            {rows.map(({ e, t }) => (
              <tr key={e.run_id}>
                <td>{formatTime(e.finished_at)}<small>{e.trigger} {e.commit}</small></td>
                {t.state === 'skipped' ? <td colSpan={5}>skipped</td> : (
                  <>
                    <td>{Object.values(t.counts).reduce((a, b) => a + b, 0)}</td><td>{t.counts.critical}</td>
                    <td>{t.new}</td><td>{t.resolved}</td><td>{t.scores.performance ?? '—'}</td>
                  </>
                )}
                <td>{e.ai_status}</td>
                <td><a href={`./data/runs/${encodeURIComponent(e.run_id)}.json`}>JSON</a></td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </Card>
  );
}

export function Activity({ data, target }: PageProps) {
  const events = data.events.filter((e) => e.target === target.id);
  return (
    <Card title="Activity timeline">
      {events.length ? (
        <>
        <p><a href="./feed.xml">RSS feed</a></p>
        <ol className="timeline" data-aura-dynamic>
          {events.slice(0, 100).map((e, i) => (
            <li key={`${e.run_id}-${e.finding_id}-${i}`} className={e.type}>
              <time dateTime={e.at}>{formatTime(e.at)}</time>
              <Badge tone={e.type === 'resolved' ? 'good' : e.severity ?? 'plain'}>{e.type}</Badge>
              <span>{e.title}</span>
            </li>
          ))}
        </ol>
        </>
      ) : <Empty title="No activity recorded">Events appear when findings are discovered, resolved or recur.</Empty>}
    </Card>
  );
}

const PIPELINE = [
  ['Trigger', 'Push, daily schedule (07:15 Asia/Kathmandu) or manual run'],
  ['Test', 'Playwright, axe-core, keyboard traversal, Lighthouse, TLS, screenshots'],
  ['Remember', 'Fingerprints classify findings as new, persistent, recurring or resolved'],
  ['Diagnose', 'Z.ai GLM interprets recorded evidence; optional and isolated'],
  ['Publish', 'Validated JSON to the aura-data branch, issues, GitHub Pages'],
] as const;

export function Architecture() {
  return (
    <>
      <Card title="How a run works">
        <ol className="flow">{PIPELINE.map(([name, text]) => <li key={name}><strong>{name}</strong><span>{text}</span></li>)}</ol>
      </Card>
      <AddSite />
      <Card title="Documentation">
        <p><a href="https://github.com/dikshant-exe/aura-site-sentinel#readme">Full documentation on GitHub</a> ·{' '}
          <a href="https://github.com/dikshant-exe/aura-site-sentinel/blob/main/docs/LAUNCH_CHECKLIST.md">Launch checklist</a></p>
      </Card>
      <Card title="Principles and limits">
        <ul>
          <li>Measurements come only from test tools; missing data is shown as missing.</li>
          <li>AI output is labelled, must cite evidence, and never changes code.</li>
          <li>Automated checks cannot prove a site is accessible, secure or bug-free.</li>
          <li><a href="./demo-site/">Browse the demonstration fixtures</a> that the demo target tests.</li>
        </ul>
      </Card>
    </>
  );
}

export function Compare({ data, target }: PageProps) {
  const runs = data.history.filter((e) => e.targets.some((t) => t.id === target.id));
  const [aId, setA] = useState(runs.length > 1 ? runs[runs.length - 2]?.run_id ?? '' : '');
  const [bId, setB] = useState(runs[runs.length - 1]?.run_id ?? '');
  const [state, setState] = useState<{ kind: 'idle' } | { kind: 'error'; message: string } | { kind: 'ready'; diff: RunDiff }>({ kind: 'idle' });
  useEffect(() => {
    if (!aId || !bId) return;
    let live = true;
    Promise.all([loadRun(aId), loadRun(bId)]).then(
      ([a, b]) => live && setState({ kind: 'ready', diff: diffRuns(a.targets.find((t) => t.id === target.id), b.targets.find((t) => t.id === target.id)) }),
      (e: unknown) => live && setState({ kind: 'error', message: e instanceof Error ? e.message : String(e) }),
    );
    return () => { live = false; };
  }, [aId, bId, target.id]);
  if (runs.length < 2) return <Card><Empty title="Two runs are needed">Comparison becomes available after a second run is stored.</Empty></Card>;
  const pick = (label: string, value: string, set: (v: string) => void) => (
    <label>{label}{' '}
      <select value={value} onChange={(e) => set(e.target.value)}>
        {runs.map((r) => <option key={r.run_id} value={r.run_id}>{formatTime(r.finished_at)}</option>)}
      </select>
    </label>
  );
  const score = (id: string) => runs.find((r) => r.run_id === id)?.targets.find((t) => t.id === target.id)?.scores ?? {};
  return (
    <>
      <Card title="Compare two runs">
        <div className="tools">{pick('Earlier', aId, setA)}{pick('Later', bId, setB)}</div>
        <p className="muted" data-aura-dynamic>
          {['performance', 'accessibility', 'seo'].map((k) => `${k}: ${score(aId)[k] ?? '—'} → ${score(bId)[k] ?? '—'}`).join(' · ')}
        </p>
      </Card>
      {state.kind === 'error' && <Card><div role="alert"><Empty title="Could not load a run">{state.message}</Empty></div></Card>}
      {state.kind === 'ready' && (
        <>
          <Card title={`New in the later run (${state.diff.added.length})`}>
            <FindingList findings={state.diff.added} empty="No new findings." />
          </Card>
          <Card title={`Resolved since the earlier run (${state.diff.resolved.length})`}>
            <FindingList findings={state.diff.resolved} empty="Nothing was resolved." />
          </Card>
          <Card title={`Severity changed (${state.diff.changed.length})`}>
            {state.diff.changed.length ? <ul>{state.diff.changed.map((c) => (
              <li key={c.after.id}>{c.after.title}: <Badge tone={c.before.severity}>{c.before.severity}</Badge> → <Badge tone={c.after.severity}>{c.after.severity}</Badge></li>
            ))}</ul> : <Empty title="No severity changes" />}
            <p className="muted">{state.diff.unchanged} finding(s) unchanged.</p>
          </Card>
        </>
      )}
    </>
  );
}

export function Guide() {
  return (
    <>
      <Card title="Start here">
        <ol>
          <li><b>Overview</b> shows how many problems were found and whether they are getting better.</li>
          <li><b>All Findings</b> lists every problem. Type in the search box, filter by severity, then open one to see the proof and how to fix it. Press <kbd>/</kbd> to jump to search.</li>
          <li>Use the target buttons at the top right to switch between the demo and your live site.</li>
          <li><b>Compare Runs</b> shows what got fixed or broke between two scans.</li>
          <li><b>Colour theme</b> is the button at the top right of every page: system, light or dark.</li>
        </ol>
      </Card>
      <Card title="Terms in plain words">
        <ul>
          <li><b>Critical</b> breaks the site, <b>serious</b> blocks some visitors, <b>moderate</b> is noticeable, <b>minor</b> is polish.</li>
          <li><b>Verified</b> means the problem was seen again or measured directly. <b>Needs manual verification</b> means AURA is only pointing something out.</li>
          <li><b>AI interpretation</b> is generated text that explains a finding. It never changes the measurements.</li>
        </ul>
      </Card>
      <Card title="Add your own website">
        <p>Open <a href="#/architecture">Architecture and Documentation</a> and use the “Add your website” box. It writes the setting for you to paste into <code>config/aura.json</code>. Only scan sites you own or may test.</p>
      </Card>
    </>
  );
}
