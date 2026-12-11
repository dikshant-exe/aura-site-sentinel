# Launch checklist

## Done
- Landing page, 404 page, crash screen, loading, empty and error states
- Title, description, canonical, Open Graph and social card, structured data, sitemap
- Favicon, app icons, web app manifest
- Privacy, terms and accessibility pages
- Content Security Policy, no cookies or trackers, self-hosted fonts
- Secret redaction, least-privilege workflow tokens, pinned actions, CodeQL, Dependabot
- Responsive layout, keyboard focus styles, reduced-motion support
- Automated tests, live smoke test, daily self-monitoring
- README, license, changelog, contributing and security policies

## Needs the owner
- [ ] Review the privacy, terms and accessibility text (it is not legal advice)
- [ ] Add a general Z.ai API key with balance and confirm one successful diagnosis
- [ ] Protect the `main` branch and require CI (Settings, Rules)
- [ ] Enable private vulnerability reporting and secret scanning (Settings, Security)
- [ ] Add the site to Google Search Console and submit `sitemap.xml`
- [ ] Add repository description, website link and topics
- [ ] Test by hand on a real phone and with a screen reader

## Not possible or not applicable
- Custom response headers: GitHub Pages does not support them
- `robots.txt` and `security.txt` are only honoured at a domain root, so they need a custom domain
- Cookie banner: no cookies are set
- Database backups, login and payments: there are none
