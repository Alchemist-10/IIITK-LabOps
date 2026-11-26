param(
    [Parameter(Mandatory=$true)][string]$Project,
    [Parameter(Mandatory=$true)][string]$ServiceAccount,
    [Parameter(Mandatory=$true)][string]$CloudSqlInstance,
    [string]$Region = 'asia-south1',
    [ValidateSet('groq', 'gemini', 'offline')][string]$AiMode = 'groq'
)
$ErrorActionPreference = 'Stop'
# Secrets must already exist in Secret Manager. No secret values are passed on the command line.
$secretBindings = 'LABOPS_DATABASE_URL=labops-database-url:latest,LABOPS_AUTH_SECRET=labops-auth-secret:latest,LABOPS_ADMIN_EMAIL=labops-admin-email:latest,LABOPS_ADMIN_PASSWORD=labops-admin-password:latest'
if ($AiMode -eq 'groq') { $secretBindings += ',GROQ_API_KEY=labops-groq-api-key:latest' }
$deploymentArguments = @(
    'run', 'deploy', 'labops', '--project', $Project, '--region', $Region, '--source', '.',
    '--no-allow-unauthenticated', '--service-account', $ServiceAccount,
    '--add-cloudsql-instances', $CloudSqlInstance, '--min', '1', '--max-instances', '3', '--concurrency', '8',
    '--no-cpu-throttling', '--cpu', '2', '--memory', '2Gi', '--timeout', '600s',
    '--set-env-vars', "LABOPS_ENV=production,LABOPS_SEED_DEMO=false,LABOPS_AI_MODE=$AiMode,LABOPS_ROOT=/app,GOOGLE_CLOUD_PROJECT=$Project,GOOGLE_CLOUD_LOCATION=global,LABOPS_TRACE_EXPORTER=cloudtrace",
    '--set-secrets', $secretBindings
)
Push-Location (Join-Path $PSScriptRoot '..')
try { & gcloud @deploymentArguments } finally { Pop-Location }
if ($LASTEXITCODE -ne 0) { throw 'Cloud Run deployment failed' }
