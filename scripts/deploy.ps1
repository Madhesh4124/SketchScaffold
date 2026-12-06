param(
    [string]$Project = 'sketchscaffold-4124',
    [string]$Region = 'asia-south1',
    [string]$Tag = '0.1.0',
    [switch]$SkipBuild
)
$ErrorActionPreference = 'Stop'
Set-Location (Split-Path $PSScriptRoot -Parent)
if ($Project -notmatch '^[a-z][a-z0-9-]{4,28}[a-z0-9]$' -or $Tag -notmatch '^[a-zA-Z0-9._-]+$') {
    throw 'Invalid project ID or image tag'
}
$image = "$Region-docker.pkg.dev/$Project/sketchscaffold/demo:$Tag"
$runtime = "sketchscaffold-demo@$Project.iam.gserviceaccount.com"
if (-not $SkipBuild) {
    docker build --tag $image .
    if ($LASTEXITCODE -ne 0) { throw 'Container build failed' }
}
docker push $image
if ($LASTEXITCODE -ne 0) { throw 'Container push failed' }
$digest = docker image inspect --format '{{index .RepoDigests 0}}' $image
if ($LASTEXITCODE -ne 0 -or $digest -notmatch '@sha256:[a-f0-9]{64}$') {
    throw 'Could not resolve the immutable image digest'
}
New-Item -ItemType Directory -Force .sketchscaffold | Out-Null
$envFile = '.sketchscaffold/deploy-env.yaml'
if (-not (Test-Path -LiteralPath $envFile)) {
    $salt = [guid]::NewGuid().ToString('N') + [guid]::NewGuid().ToString('N')
    @"
DEMO_LIVE_ENABLED: "1"
DEMO_DAILY_LIMIT: "20"
DEMO_QUOTA_PROJECT: "$Project"
DEMO_CLIENT_SALT: "$salt"
"@ | Set-Content -LiteralPath $envFile -Encoding utf8
}
gcloud run deploy sketchscaffold --image=$digest --project=$Project --region=$Region `
    --service-account=$runtime --allow-unauthenticated --port=8080 `
    --min=0 --max=1 --min-instances=0 --max-instances=1 --concurrency=4 `
    --cpu=1 --memory=512Mi --timeout=300 --no-cpu-boost `
    --env-vars-file=$envFile `
    '--set-secrets=GEMINI_API_KEY=GEMINI_API_KEY:latest,NVIDIA_API_KEY=NVIDIA_API_KEY:latest' `
    --quiet
if ($LASTEXITCODE -ne 0) { throw 'Cloud Run deployment failed' }
gcloud run services describe sketchscaffold --project=$Project --region=$Region --format='value(status.url)'
