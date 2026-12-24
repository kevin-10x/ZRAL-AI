# Deploying Zral AI on Google Cloud Free Tier

Zral AI is packaged as a single Node.js 22 container (`Dockerfile`) serving both the compiled React frontend (`frontend/dist`) and the Express API (`/api/v1/*`) powered by Gemini.

## Free-Tier Cloud Run Settings
Both CI/CD pipelines (`/.github/workflows/ci-cd.yml` and `/cloudbuild.yaml`) configure Cloud Run to stay inside Google Cloud's Always Free tier:
- Regions eligible for Cloud Run free tier: `us-central1`, `us-east1`, or `us-west1`
- `--min-instances=0` (scales to zero when idle)
- `--max-instances=1` (prevents unexpected scaling charges)
- `--memory=512Mi --cpu=1 --cpu-throttling` (minimal billable usage)
- `--port=8080`

## 1. Local Docker Run
Copy `.env.example` to `.env`, set `GEMINI_API_KEY` and `SECRET_KEY`, and run:

```bash
docker compose up --build
```

Open `http://localhost:3000`.

## 2. One-Time Google Cloud Setup
Replace `YOUR_PROJECT_ID` and `us-central1` with your project and free-tier region.

```bash
export PROJECT_ID="YOUR_PROJECT_ID"
export REGION="us-central1"
export REPO="zral-ai"

gcloud config set project "$PROJECT_ID"
gcloud services enable run.googleapis.com artifactregistry.googleapis.com secretmanager.googleapis.com cloudbuild.googleapis.com

# Create Artifact Registry repository
gcloud artifacts repositories create "$REPO" \
  --repository-format=docker \
  --location="$REGION"

# Store runtime secrets in Secret Manager
printf "%s" "YOUR_GEMINI_API_KEY" | gcloud secrets create GEMINI_API_KEY --data-file=-
openssl rand -hex 32 | tr -d '\n' | gcloud secrets create SECRET_KEY --data-file=-
```

Grant the Cloud Run runtime service account access to both secrets (`roles/secretmanager.secretAccessor`).

## 3. Manual Deploy via Cloud Build
```bash
gcloud builds submit --config cloudbuild.yaml --substitutions=_REGION=$REGION,_REPO=$REPO
```

## 4. Automated Deploy via GitHub Actions
Configure Workload Identity Federation for your GitHub repository, then add these **Repository Variables** in GitHub Settings → Secrets and variables → Actions → Variables:

- `GCP_PROJECT_ID`: Your Google Cloud project ID
- `GCP_REGION`: `us-central1` (or `us-east1` / `us-west1`)
- `ARTIFACT_REPO`: `zral-ai`
- `GCP_WIF_PROVIDER`: Full Workload Identity Provider resource name
- `GCP_SERVICE_ACCOUNT`: Deployer service account email
- `GEMINI_MODEL`: Optional override (defaults to `gemini-helium`)

Pushing to `main` runs linting, typechecking, unit tests, frontend build, Docker build verification, and deploys to Cloud Run when `GCP_PROJECT_ID` is set. Pull requests run CI checks only.

## Notes on Persistence
The current unified server uses in-memory storage, so workspaces and projects reset when Cloud Run scales down to zero or restarts. For durable multi-session storage across cold starts, connect the backend to Cloud SQL (PostgreSQL) or Firestore.
