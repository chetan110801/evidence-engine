# How things are called at Google. For release.sh and setup.sh, which both have to mean the same.
# shellcheck shell=bash disable=SC2034

SERVICE=${SERVICE:-evidence-engine}
REGION=${REGION:-asia-southeast1} # Singapore: next to the database (docs/DESIGN.md, section 15)

# What your own documents need on top. Every name comes from the project's, and no two projects in
# the world share one.
own_documents() {
  PROJECT=$(gcloud config get-value project)
  NUMBER=$(gcloud projects describe "$PROJECT" --format 'value(projectNumber)')
  BUCKET=$PROJECT-documents
  QUEUE=documents
  APP=$SERVICE@$PROJECT.iam.gserviceaccount.com           # what the app may do
  CALLER=$SERVICE-queue@$PROJECT.iam.gserviceaccount.com  # who signs the calls of the queue
  ADDRESS=https://$SERVICE-$NUMBER.$REGION.run.app        # where the queue finds the app
}
