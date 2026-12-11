import type { ActivityEvent, Dataset, Finding, IndexEntry, Run, Severity, TargetRun } from './types';

export const SCHEMA_VERSION = 1;
export const SEVERITIES: Severity[] = ['critical', 'serious', 'moderate', 'minor'];

export class NoData extends Error {}

async function getJson<T>(path: string): Promise<T> {
  const response = await fetch(path, { cache: 'no-cache' });
  if (response.status === 404) throw new NoData(path);
  if (!response.ok) throw new Error(`${path} returned HTTP ${response.status}`);
  const type = response.headers.get('content-type') ?? '';
  if (type.includes('text/html')) throw new NoData(path);
  return (await response.json()) as T;
}

export function checkVersion(value: { schema_version?: number }): void {
  if (value.schema_version !== SCHEMA_VERSION) {
    throw new Error(`Unsupported data schema version: ${String(value.schema_version)}`);
  }
}

export async function loadDataset(): Promise<Dataset> {
  const [run, index, events] = await Promise.all([
    getJson<Run>('./data/latest.json'),
    getJson<{ schema_version: number; runs: IndexEntry[] }>('./data/index.json'),
    getJson<{ schema_version: number; events: ActivityEvent[] }>('./data/events.json'),
  ]);
  [run, index, events].forEach(checkVersion);
  return { run, history: index.runs, events: events.events };
}

export const bySeverity = (findings: Finding[]): Finding[] =>
  [...findings].sort((a, b) => SEVERITIES.indexOf(a.severity) - SEVERITIES.indexOf(b.severity));

export const defaultTarget = (targets: TargetRun[]): string =>
  (targets.find((t) => t.state === 'scanned' && t.kind === 'live') ??
    targets.find((t) => t.state === 'scanned') ?? targets[0])?.id ?? '';

export const formatTime = (iso: string): string => {
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) return '—';
  return `${new Intl.DateTimeFormat('en-GB', {
    day: '2-digit', month: 'short', year: 'numeric', hour: '2-digit', minute: '2-digit', timeZone: 'Asia/Kathmandu',
  }).format(date)} NPT`;
};

/** Run history links are only followed when they point at GitHub. */
export const safeExternal = (url: string): string | undefined =>
  /^https:\/\/(github\.com|dequeuniversity\.com)\//.test(url) ? url : undefined;

export const matches = (f: Finding, query: string): boolean =>
  `${f.title} ${f.page} ${f.rule} ${f.category}`.toLowerCase().includes(query.trim().toLowerCase());

/** Quotes every cell and defuses spreadsheet formulas, because page text is untrusted. */
export function toCsv(findings: Finding[]): string {
  const cell = (v: string) => `"${(/^[=+\-@\t\r]/.test(v) ? `'${v}` : v).replaceAll('"', '""')}"`;
  const rows = findings.map((f) => [f.severity, f.status, f.category, f.rule, f.page, f.title, f.remediation]);
  return [['severity', 'status', 'category', 'rule', 'page', 'title', 'remediation'], ...rows]
    .map((r) => r.map(cell).join(',')).join('\r\n');
}

export const imagePath = (path: string): string | undefined =>
  /^visual\/[a-z0-9-]+\/[a-z0-9-]+\.webp$/.test(path) ? `./data/${path}` : undefined;
