#!/usr/bin/env bash
# Combine the built dashboard with measured data and the demo fixtures.
set -euo pipefail
data="${1:-data}"
test -d dist || { echo "run 'npm run build' first" >&2; exit 1; }
rm -rf dist/data dist/demo-site
cp -r fixtures/site dist/demo-site
# GitHub Pages serves 404.html at any depth, so its links need the absolute base path.
sed -i "s|__BASE__|${BASE_PATH:-/}|g" dist/404.html
sed -i "s|__SITE__|${SITE_URL:-http://localhost:8000/}|g" dist/*.html dist/sitemap.xml dist/robots.txt
if [ -f "$data/latest.json" ]; then
  mkdir -p dist/data
  cp -r "$data/latest.json" "$data/index.json" "$data/events.json" "$data/runs" dist/data/
  if [ -f "$data/feed.xml" ]; then cp "$data/feed.xml" dist/feed.xml; fi
  if [ -f "$data/badge.json" ]; then cp "$data/badge.json" dist/data/; fi
  if [ -d "$data/visual" ]; then cp -r "$data/visual" dist/data/; fi
fi
