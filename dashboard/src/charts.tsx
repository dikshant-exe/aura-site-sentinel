export interface Series { name: string; color: string; values: (number | null)[] }

/** Dependency-free SVG line chart. Missing measurements leave gaps; nothing is interpolated. */
export function LineChart({ series, labels, max, title, unit = '' }: {
  series: Series[]; labels: string[]; max?: number; title: string; unit?: string;
}) {
  const known = series.flatMap((s) => s.values).filter((v): v is number => v !== null);
  if (!known.length) return <p className="muted">No measurements recorded yet.</p>;
  const W = 640, H = 200, L = 40, R = 10, T = 10, B = 22;
  const top = max ?? Math.max(4, Math.ceil(Math.max(...known) * 1.15));
  const x = (i: number) => (labels.length === 1 ? (L + W - R) / 2 : L + (i * (W - L - R)) / (labels.length - 1));
  const y = (v: number) => T + (1 - v / top) * (H - T - B);
  return (
    <figure className="chart">
      <svg viewBox={`0 0 ${W} ${H}`} role="img" aria-label={`${title}. ${labels.length} run(s). Latest: ${series
        .map((s) => `${s.name} ${s.values.at(-1) ?? 'not measured'}`).join(', ')}`}>
        {[0, 0.5, 1].map((f) => (
          <g key={f}>
            <line x1={L} x2={W - R} y1={y(top * f)} y2={y(top * f)} className="grid" />
            <text x={L - 6} y={y(top * f) + 4} textAnchor="end">{Math.round(top * f)}</text>
          </g>
        ))}
        <text x={L} y={H - 4}>{labels[0]}</text>
        {labels.length > 1 && <text x={W - R} y={H - 4} textAnchor="end">{labels.at(-1)}</text>}
        {series.map((s) => (
          <g key={s.name} style={{ color: s.color }}>
            {s.values.slice(1).map((v, i) => {
              const prev = s.values[i];
              return v === null || prev === null || prev === undefined ? null : (
                <line key={i} x1={x(i)} y1={y(prev)} x2={x(i + 1)} y2={y(v)} stroke="currentColor" strokeWidth="2" />
              );
            })}
            {s.values.map((v, i) => v === null ? null : (
              <circle key={i} cx={x(i)} cy={y(v)} r="3.5" fill="currentColor">
                <title>{`${s.name}: ${v}${unit} (${labels[i]})`}</title>
              </circle>
            ))}
          </g>
        ))}
      </svg>
      <figcaption>
        {series.map((s) => (
          <span key={s.name}><i style={{ background: s.color }} />{s.name}</span>
        ))}
      </figcaption>
    </figure>
  );
}

export function Ring({ value, label }: { value: number | null | undefined; label: string }) {
  const known = typeof value === 'number';
  const tone = !known ? 'var(--muted)' : value >= 90 ? 'var(--good)' : value >= 50 ? 'var(--moderate)' : 'var(--critical)';
  return (
    <div className="ring">
      <svg viewBox="0 0 80 80" role="img" aria-label={`${label}: ${known ? value : 'not measured'}`}>
        <circle cx="40" cy="40" r="34" fill="none" stroke="var(--line)" strokeWidth="6" />
        {known && (
          <circle cx="40" cy="40" r="34" fill="none" stroke={tone} strokeWidth="6" strokeLinecap="round"
            strokeDasharray={`${(value / 100) * 213.6} 213.6`} transform="rotate(-90 40 40)" />
        )}
        <text x="40" y="46" textAnchor="middle">{known ? value : '—'}</text>
      </svg>
      <span>{label}</span>
    </div>
  );
}
