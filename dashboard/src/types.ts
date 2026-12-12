/** Mirrors engine/aura/models.py (see /schemas for the authoritative JSON Schemas). */
export type Severity = 'critical' | 'serious' | 'moderate' | 'minor';
export type Category = 'health' | 'accessibility' | 'performance' | 'security' | 'seo' | 'trust';

export interface Diagnosis {
  status: 'ok' | 'unavailable'; reason: string; model: string; generated_at: string; summary: string;
  likely_cause: string; affected_functionality: string; user_impact?: string; severity: Severity | null; confidence: number | null;
  repairs: string[]; verification: string[]; evidence_ids: string[];
}
export interface Finding {
  id: string; category: Category; rule: string; title: string; severity: Severity; page: string; url: string;
  selector: string; evidence: { id: string; kind: string; detail: string }[]; remediation: string;
  help_url: string; verified: boolean; status: 'new' | 'persistent' | 'recurring' | 'resolved';
  first_seen: string; last_seen: string; resolved_at: string; occurrences: number;
  issue_number: number | null; why?: string; manual?: boolean; resolution?: string; diagnosis: Diagnosis | null;
}
export interface TargetRun {
  id: string; name: string; kind: 'demo' | 'live'; base_url: string; state: 'scanned' | 'skipped';
  note: string; available: boolean;
  pages: { path: string; url: string; http_status: number | null; load_ms: number | null; title: string;
    ok: boolean; error: string; links_checked: number }[];
  lighthouse: { page: string; scores: Record<string, number | null>; metrics: Record<string, number | null>;
    version: string; error: string }[];
  visual: { page: string; viewport: string; status: string; diff_ratio: number | null; current: string;
    previous: string; diff: string; note: string }[];
  tls: { applicable: boolean; host: string; valid: boolean | null; issuer: string; expires_at: string;
    days_remaining: number | null; error: string };
  findings: Finding[]; resolved: Finding[]; errors: string[]; suppressed?: number; third_parties?: { host: string; tracker: boolean; pages: string[] }[];
}
export interface Run {
  schema_version: number; run_id: string; started_at: string; finished_at: string; trigger: string;
  commit: string; run_url: string; targets: TargetRun[];
  ai: { status: 'ok' | 'partial' | 'unavailable' | 'disabled'; model: string; calls: number;
    diagnosed: number; cached: number; tokens_in?: number; tokens_out?: number; reason: string };
}
export interface TargetSummary {
  id: string; name: string; kind: 'demo' | 'live'; state: 'scanned' | 'skipped'; available: boolean;
  counts: Record<Severity, number>; by_category: Record<Category, number>; new: number; resolved: number;
  scores: Record<string, number | null>; metrics: Record<string, number | null>;
}
export interface IndexEntry {
  run_id: string; finished_at: string; trigger: string; commit: string; run_url: string; ai_status: string;
  targets: TargetSummary[];
}
export interface ActivityEvent {
  at: string; run_id: string; target: string; type: string; title: string; severity: Severity | null;
  finding_id: string;
}
export interface Dataset { run: Run; history: IndexEntry[]; events: ActivityEvent[] }
