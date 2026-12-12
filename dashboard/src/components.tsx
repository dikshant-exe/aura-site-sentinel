import { useState, type ReactNode } from 'react';
import { buildFixPrompt, bySeverity, friendlyAiReason, formatTime, matches, safeExternal, SEVERITIES, toCsv } from './data';
import type { Finding } from './types';

export const Card = ({ title, aside, children }: { title?: string; aside?: ReactNode; children: ReactNode }) => (
  <section className="card">
    {title && <header><h2>{title}</h2>{aside}</header>}
    {children}
  </section>
);

export const Stat = ({ label, value, hint }: { label: string; value: ReactNode; hint?: string }) => (
  <div className="stat">
    <dt>{label}</dt>
    <dd data-aura-dynamic>{value}</dd>
    {hint && <small>{hint}</small>}
  </div>
);

export const Badge = ({ tone, children }: { tone: string; children: ReactNode }) => (
  <span className={`badge ${tone}`}>{children}</span>
);

export const Empty = ({ title, children }: { title: string; children?: ReactNode }) => (
  <div className="empty"><strong>{title}</strong>{children && <p>{children}</p>}</div>
);

export function DiagnosisBlock({ finding }: { finding: Finding }) {
  const d = finding.diagnosis;
  if (!d) return <p className="muted">No AI diagnosis was requested (minor findings are skipped).</p>;
  if (d.status !== 'ok') return <p className="muted">AI diagnosis unavailable: {friendlyAiReason(d.reason)}</p>;
  return (
    <div className="ai">
      <h4>AI interpretation <small>{d.model} · confidence {Math.round((d.confidence ?? 0) * 100)}% · estimated severity {d.severity}</small></h4>
      <p>{d.summary}</p>
      <p><b>Likely cause.</b> {d.likely_cause}</p>
      <p><b>Affects.</b> {d.affected_functionality}</p>
      {d.user_impact && <p><b>Visitor impact.</b> {d.user_impact}</p>}
      <b>Repairs</b><ul>{d.repairs.map((r, i) => <li key={i}>{r}</li>)}</ul>
      <b>How to verify</b><ul>{d.verification.map((r, i) => <li key={i}>{r}</li>)}</ul>
      <small>Based on evidence {d.evidence_ids.join(', ')}. Generated text: review before acting.</small>
    </div>
  );
}

export function CopyFixPrompt({ finding }: { finding: Finding }) {
  const [done, setDone] = useState(false);
  const copy = async () => {
    const text = buildFixPrompt(finding);
    try {
      await navigator.clipboard.writeText(text);
      setDone(true);
      setTimeout(() => setDone(false), 2000);
    } catch {
      window.prompt('Copy this prompt', text);
    }
  };
  return <button type="button" onClick={copy}>{done ? 'Prompt copied' : 'Copy fix prompt'}</button>;
}

export function CopyLink({ finding }: { finding: Finding }) {
  const [done, setDone] = useState(false);
  const copy = async () => {
    const link = `${window.location.origin}${window.location.pathname}#/findings?f=${finding.id}`;
    try {
      await navigator.clipboard.writeText(link);
      setDone(true);
      setTimeout(() => setDone(false), 2000);
    } catch {
      window.prompt('Copy this link', link);
    }
  };
  return <button type="button" onClick={copy}>{done ? 'Link copied' : 'Copy link'}</button>;
}

export function FindingItem({ finding, open = false }: { finding: Finding; open?: boolean }) {
  const help = safeExternal(finding.help_url);
  return (
    <details className="finding" id={`f-${finding.id}`} open={open}>
      <summary>
        <Badge tone={finding.severity}>{finding.severity}</Badge>
        <span className="grow">{finding.title}<small>{finding.page} · {finding.category}</small></span>
        <Badge tone="plain">{finding.status}</Badge>
      </summary>
      <div className="body">
        {finding.why && <p><b>Why it matters.</b> {finding.why}</p>}
        {finding.manual && <p className="muted">Needs manual verification: this is an observation, not a confirmed fault.</p>}
        {finding.resolution === 'page-removed' && <p className="muted">Closed because the page no longer exists (HTTP 404/410).</p>}
        <h4>Measured evidence</h4>
        <ul className="evidence">
          {finding.evidence.map((e) => <li key={e.id}><code>{e.id} · {e.kind}</code> {e.detail}</li>)}
        </ul>
        <p><b>Rule-based repair.</b> {finding.remediation} {help && <a href={help} rel="noreferrer">Rule documentation</a>}</p>
        <p className="muted">
          First seen {formatTime(finding.first_seen)} · seen {finding.occurrences} time(s) ·{' '}
          {finding.verified ? 'verified' : 'not yet verified'}
          {finding.issue_number ? ` · GitHub issue #${finding.issue_number}` : ''}
        </p>
        <DiagnosisBlock finding={finding} />
        <p><CopyLink finding={finding} /> <CopyFixPrompt finding={finding} /></p>
      </div>
    </details>
  );
}

export function FindingList({ findings, empty }: { findings: Finding[]; empty: string }) {
  const [severity, setSeverity] = useState('all');
  const [query, setQuery] = useState('');
  if (!findings.length) return <Empty title="Nothing detected">{empty}</Empty>;
  const shown = bySeverity(findings)
    .filter((f) => (severity === 'all' || f.severity === severity) && matches(f, query));
  const download = () => {
    const link = document.createElement('a');
    link.href = URL.createObjectURL(new Blob([toCsv(shown)], { type: 'text/csv' }));
    link.download = 'aura-findings.csv';
    link.click();
    URL.revokeObjectURL(link.href);
  };
  return (
    <>
      <div className="tools">
        <input type="search" value={query} onChange={(e) => setQuery(e.target.value)}
          placeholder="Search findings" aria-label="Search findings" />
        <button type="button" onClick={download} disabled={!shown.length}>Download CSV</button>
      </div>
      <div className="chips" role="group" aria-label="Filter by severity">
        {['all', ...SEVERITIES].map((s) => (
          <button key={s} type="button" aria-pressed={severity === s} onClick={() => setSeverity(s)}>
            {s} ({s === 'all' ? findings.length : findings.filter((f) => f.severity === s).length})
          </button>
        ))}
      </div>
      {shown.length ? shown.map((f) => <FindingItem key={f.id} finding={f} />)
        : <Empty title="No findings match this filter" />}
    </>
  );
}
