const FEATURES = [
  ['Real browser testing', 'Load failures, broken links, script errors, missing files and phone layout problems.'],
  ['Accessibility', 'axe-core rules and keyboard traversal, with the affected elements as evidence.'],
  ['Performance and SEO', 'Lighthouse scores and Core Web Vitals, tracked to catch regressions.'],
  ['Security basics', 'Passive checks of headers, cookies, certificates and mixed content.'],
  ['Visual changes', 'Desktop and mobile screenshots compared with the previous run.'],
  ['Memory and diagnosis', 'Knows what is new or resolved. Optional AI explains likely causes from evidence.'],
] as const;

const FAQ = [
  ['Does AURA change my code?', 'No. It reports problems and suggests repairs. It never edits, merges or deploys your code.'],
  ['Do I need a server?', 'No. It runs on GitHub Actions and publishes to GitHub Pages.'],
  ['Does it work without AI?', 'Yes. All measurements run without an AI key.'],
  ['Which sites can I test?', 'Only sites you own or have permission to test.'],
] as const;

export function Landing() {
  return (
    <div className="landing">
      <a className="skip" href="#main" onClick={(e) => { e.preventDefault(); document.getElementById('main')?.focus(); }}>Skip to content</a>
      <header>
        <a className="brand" href="#/"><img src="./icon.svg" alt="" width="34" height="34" /><span>AURA</span></a>
        <nav aria-label="Primary"><a href="#/overview">Dashboard</a><a href="#/architecture">Docs</a><a href="https://github.com/dikshant-exe/aura-site-sentinel">GitHub</a></nav>
      </header>
      <main id="main" tabIndex={-1}>
        <section className="hero">
          <h1>Find what broke on your website, with the evidence</h1>
          <p>AURA tests your site every day in a real browser, remembers the results and explains what to fix.</p>
          <div className="cta"><a className="button" href="#/overview">View live results</a><a href="https://github.com/dikshant-exe/aura-site-sentinel#monitor-your-own-website">Monitor your own site</a></div>
        </section>
        <h2>What it checks</h2>
        <ul className="features">{FEATURES.map(([title, text]) => <li key={title} className="card"><h3>{title}</h3><p>{text}</p></li>)}</ul>
        <h2>Questions</h2>
        {FAQ.map(([q, a]) => <details key={q} className="finding"><summary>{q}</summary><div className="body"><p>{a}</p></div></details>)}
      </main>
      <footer><a href="./privacy.html">Privacy</a><a href="./terms.html">Terms</a><a href="./accessibility.html">Accessibility</a><span>MIT licensed · Dikshant Shrestha</span></footer>
    </div>
  );
}
