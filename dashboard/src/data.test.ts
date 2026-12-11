import { describe, expect, it } from 'vitest';
import { bySeverity, checkVersion, defaultTarget, formatTime, imagePath, safeExternal } from './data';
import type { Finding, TargetRun } from './types';

describe('dashboard data helpers', () => {
  it('orders findings worst first', () => {
    const list = [{ severity: 'minor' }, { severity: 'critical' }, { severity: 'serious' }] as Finding[];
    expect(bySeverity(list).map((f) => f.severity)).toEqual(['critical', 'serious', 'minor']);
  });
  it('prefers a scanned live target and falls back to the demo', () => {
    const demo = { id: 'demo', kind: 'demo', state: 'scanned' } as TargetRun;
    const live = { id: 'live', kind: 'live', state: 'scanned' } as TargetRun;
    expect(defaultTarget([demo, live])).toBe('live');
    expect(defaultTarget([demo, { ...live, state: 'skipped' }])).toBe('demo');
    expect(defaultTarget([])).toBe('');
  });
  it('rejects unknown schema versions', () => {
    expect(() => checkVersion({ schema_version: 99 })).toThrow(/schema/);
  });
  it('only links to trusted hosts and local images', () => {
    expect(safeExternal('javascript:alert(1)')).toBeUndefined();
    expect(safeExternal('https://github.com.evil.test/')).toBeUndefined();
    expect(safeExternal('https://github.com/a/b')).toBeDefined();
    expect(imagePath('../secret')).toBeUndefined();
    expect(imagePath('visual/demo-lab/ab12-desktop.webp')).toBe('./data/visual/demo-lab/ab12-desktop.webp');
  });
  it('shows Nepal time', () => {
    expect(formatTime('2026-01-01T00:00:00Z')).toContain('05:45 NPT');
    expect(formatTime('nonsense')).toBe('—');
  });
});
