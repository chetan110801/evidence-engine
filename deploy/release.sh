#!/usr/bin/env bash
# A release: start the new version without visitors, ask it three questions, then send them over.
#
#   PAGE_ORIGIN=https://... deploy/release.sh    release the commit you are on
#   deploy/release.sh undo                       send the visitors back to the version before
#
# Needs gcloud, signed in, with the project set, and two secrets in Secret Manager.
# Never run against Google Cloud yet: tests/test_release.py runs it with a stand-in for gcloud.
set -euo pipefail
cd "$(dirname "$0")/.."

SERVICE=${SERVICE:-evidence-engine}
REGION=${REGION:-asia-south1} # Mumbai: close to the first visitors

run() { gcloud run "$@" --region "$REGION" --quiet; }

# One field of an entry in the list of versions and their share of the visitors.
#   version percent 100 revisionName   ->   the version that has all visitors
version() {
  run services describe "$SERVICE" --format json | python3 -c '
import json, sys
key, value, field = sys.argv[1:]
entries = json.load(sys.stdin)["status"]["traffic"]
print(next((e[field] for e in entries if str(e.get(key)) == value), ""))' "$@"
}

if [ "${1:-}" = undo ]; then
  run services update-traffic "$SERVICE" --to-tags previous=100
  echo "The visitors are back on the version before."
  exit
fi

: "${PAGE_ORIGIN:?Set it to the address of the page: no other page may call the API}"
if [ -n "$(git status --porcelain)" ]; then
  echo "Commit first. A release is one commit, so that every answer can be traced to it." >&2
  exit 1
fi
release=$(git rev-parse --short HEAD)

# The newest version of a key, as a number. With "latest", a new key would reach the visitors
# whenever the container happens to start again, without a single question asked.
newest() {
  gcloud secrets versions describe latest --secret "$1" --format 'value(name)' | sed 's|.*/||'
}
model_key=$(newest openrouter-api-key)
search_key=$(newest openalex-api-key)

without_visitors=(--no-traffic)
old=$(version percent 100 revisionName 2>/dev/null || true)
if [ -z "$old" ]; then without_visitors=(); fi # the very first version: nobody to keep away

# One container at most: the limits per visitor live in its memory, and it caps the bill.
run deploy "$SERVICE" --source . --tag candidate ${without_visitors[@]+"${without_visitors[@]}"} \
  --allow-unauthenticated --max-instances 1 --concurrency 40 --cpu 1 --memory 512Mi --timeout 60 \
  --set-env-vars "RELEASE=$release,PAGE_ORIGIN=$PAGE_ORIGIN" \
  --set-secrets "OPENROUTER_API_KEY=openrouter-api-key:$model_key,OPENALEX_API_KEY=openalex-api-key:$search_key"

if ! uv run --locked python -m evals.smoke "$(version tag candidate url)"; then
  echo "Not released: the visitors stay on ${old:-the page without an API}." >&2
  exit 1
fi

if [ -n "$old" ]; then run services update-traffic "$SERVICE" --update-tags "previous=$old"; fi
run services update-traffic "$SERVICE" --to-tags candidate=100
echo "Released $release. To go back: deploy/release.sh undo"
