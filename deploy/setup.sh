#!/usr/bin/env bash
# Once, before the first release with your own documents: a private place for the files, a queue that
# lets them be read one after the other, and two accounts that may do only what they have to.
#
#   deploy/setup.sh
#
# Needs gcloud, signed in, with the project set, and the secrets that release.sh names. It can run
# again at any time: what is there stays, and gets the settings below.
# Never run against Google Cloud yet: tests/test_release.py runs it with a stand-in for gcloud.
set -euo pipefail
cd "$(dirname "$0")/.."
source deploy/names.sh
own_documents

missing() { ! "$@" >/dev/null 2>&1; }

gcloud services enable run.googleapis.com cloudbuild.googleapis.com secretmanager.googleapis.com \
  storage.googleapis.com cloudtasks.googleapis.com

# ---------------------------------------------------------------- two accounts
# The app's own. The usual one of a new project may change everything in it, and whoever broke into
# the app could then do the same.
if missing gcloud iam service-accounts describe "$APP"; then
  gcloud iam service-accounts create "${APP%@*}" --display-name "The app"
fi
if missing gcloud iam service-accounts describe "$CALLER"; then
  gcloud iam service-accounts create "${CALLER%@*}" --display-name "The queue, when it calls the app"
fi

for secret in openrouter-api-key openalex-api-key langsmith-api-key database-url; do
  if missing gcloud secrets describe "$secret"; then continue; fi # release.sh says which it needs
  gcloud secrets add-iam-policy-binding "$secret" \
    --member "serviceAccount:$APP" --role roles/secretmanager.secretAccessor
done

# ---------------------------------------------------------------- the files
if missing gcloud storage buckets describe "gs://$BUCKET"; then
  gcloud storage buckets create "gs://$BUCKET" --location "$REGION"
fi
# Nobody can make a file public, not even by mistake. And whatever is deleted is gone: otherwise
# Google keeps it for seven more days, and we promise the opposite.
gcloud storage buckets update "gs://$BUCKET" \
  --uniform-bucket-level-access --public-access-prevention --clear-soft-delete
gcloud storage buckets add-iam-policy-binding "gs://$BUCKET" \
  --member "serviceAccount:$APP" --role roles/storage.objectUser

# ---------------------------------------------------------------- the queue
# One document at a time, because each may need half of the app's memory. After a failure it waits
# longer each time: a reading that died with the whole app counts as lost only after five minutes.
how=(--location "$REGION" --max-concurrent-dispatches 1 --max-attempts 30
  --min-backoff 10s --max-backoff 300s)
if missing gcloud tasks queues describe "$QUEUE" --location "$REGION"; then
  gcloud tasks queues create "$QUEUE" "${how[@]}"
else
  gcloud tasks queues update "$QUEUE" "${how[@]}"
fi
gcloud tasks queues add-iam-policy-binding "$QUEUE" --location "$REGION" \
  --member "serviceAccount:$APP" --role roles/cloudtasks.enqueuer
# The app asks for a call in the name of the second account, and Google's queue signs it.
for member in "$APP" "service-$NUMBER@gcp-sa-cloudtasks.iam.gserviceaccount.com"; do
  gcloud iam service-accounts add-iam-policy-binding "$CALLER" \
    --member "serviceAccount:$member" --role roles/iam.serviceAccountUser
done

echo "Ready for: FIREBASE_PROJECT=... PAGE_ORIGIN=... deploy/release.sh"
