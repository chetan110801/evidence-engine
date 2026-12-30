#!/usr/bin/env bash
# A release: start the new version without visitors, ask it three questions, then send them over.
#
#   PAGE_ORIGIN=https://... deploy/release.sh    release the commit you are on
#   deploy/release.sh undo                       send the visitors back to the version before
#
# Needs gcloud, signed in, with the project set, and two secrets in Secret Manager. A third one,
# langsmith-api-key, brings traces. With FIREBASE_PROJECT=... people can log in and add documents.
# That takes deploy/setup.sh once, and two more secrets, the addresses of the database: database-url
# is the one of the app, and database-owner-url may change the tables.
# Never run against Google Cloud yet: tests/test_release.py runs it with a stand-in for gcloud.
set -euo pipefail
cd "$(dirname "$0")/.."
source deploy/names.sh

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
keys=OPENROUTER_API_KEY=openrouter-api-key:$(newest openrouter-api-key)
keys+=,OPENALEX_API_KEY=openalex-api-key:$(newest openalex-api-key)
# Traces are an extra: without this key there are none, and the app answers all the same.
if traces=$(newest langsmith-api-key 2>/dev/null) && [ -n "$traces" ]; then
  keys+=,LANGSMITH_API_KEY=langsmith-api-key:$traces
fi

settings=RELEASE=$release,PAGE_ORIGIN=$PAGE_ORIGIN,LANGSMITH_PROJECT=$SERVICE
smoke=()
account=()
if [ -n "${FIREBASE_PROJECT:-}" ]; then
  own_documents
  account=(--service-account "$APP")
  app=$(newest database-url)
  owner=$(newest database-owner-url)
  keys+=,DATABASE_URL=database-url:$app
  settings+=,FIREBASE_PROJECT=$FIREBASE_PROJECT,FILES_BUCKET=$BUCKET,WORK_ACCOUNT=$CALLER
  settings+=,WORK_QUEUE=projects/$PROJECT/locations/$REGION/queues/$QUEUE,API_ADDRESS=$ADDRESS
  smoke=(--projects)
  # The tables first. Until the end of this script, the version before works with them as well.
  DATABASE_URL=$(gcloud secrets versions access "$app" --secret database-url)
  DATABASE_OWNER_URL=$(gcloud secrets versions access "$owner" --secret database-owner-url)
  export DATABASE_URL DATABASE_OWNER_URL
  uv run --locked python -m evidence_engine.documents.migrate
  unset DATABASE_URL DATABASE_OWNER_URL
fi

without_visitors=(--no-traffic)
old=$(version percent 100 revisionName 2>/dev/null || true)
if [ -z "$old" ]; then without_visitors=(); fi # the very first version: nobody to keep away

# One container at most: the limits per visitor live in its memory, and it caps the bill.
# The memory: four uploads of 20 MB and one document being read (512 MB at most). The time: nothing
# may take longer than that reading, and three minutes are its limit (documents/reading/).
run deploy "$SERVICE" --source . --tag candidate ${without_visitors[@]+"${without_visitors[@]}"} \
  --allow-unauthenticated --max-instances 1 --concurrency 40 --cpu 1 --memory 1Gi --timeout 300 \
  ${account[@]+"${account[@]}"} --set-env-vars "$settings" \
  --set-secrets "$keys"

if ! uv run --locked python -m evals.smoke "$(version tag candidate url)" ${smoke[@]+"${smoke[@]}"}; then
  echo "Not released: the visitors stay on ${old:-the page without an API}." >&2
  exit 1
fi

if [ -n "$old" ]; then run services update-traffic "$SERVICE" --update-tags "previous=$old"; fi
run services update-traffic "$SERVICE" --to-tags candidate=100
echo "Released $release. To go back: deploy/release.sh undo"
