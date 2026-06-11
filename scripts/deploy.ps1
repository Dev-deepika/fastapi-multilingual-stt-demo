<#
.SYNOPSIS
    Interactive deployment script for the Multilingual STT Demo.

.DESCRIPTION
    Provisions an Azure AI Speech (Cognitive Services) account in the
    subscription / region of your choice and writes the resulting key +
    endpoint into ../.env so the FastAPI app picks them up.

    Run with no arguments for a fully interactive experience, or pass any
    parameter to skip the prompt for that value.

.PARAMETER SubscriptionId
    Azure subscription ID to deploy into. Prompted if omitted.

.PARAMETER ResourceGroup
    Resource group name. Created if it doesn't exist. Prompted if omitted.

.PARAMETER Location
    Azure region. Prompted if omitted. Default: centralindia.

.PARAMETER NamePrefix
    3-15 char lowercase prefix for resource names. Prompted if omitted.

.PARAMETER SpeechSku
    'S0' (Standard, required for Fast Transcription) or 'F0' (Free).
    Default: S0.

.PARAMETER NonInteractive
    Fail instead of prompting when any required value is missing.

.EXAMPLE
    .\scripts\deploy.ps1
    # Fully interactive

.EXAMPLE
    .\scripts\deploy.ps1 -SubscriptionId <sub-id> -ResourceGroup rg-stt-demo `
        -Location centralindia -NamePrefix sttdemo

.NOTES
    Requires: Azure CLI (az), PowerShell 7+.
    The Speech key is written ONLY to a local .env file (which is .gitignored).
    It is never echoed to the console.
#>
[CmdletBinding()]
param(
    [string]$SubscriptionId,
    [string]$ResourceGroup,
    [string]$Location,
    [string]$NamePrefix,
    [ValidateSet('S0', 'F0')]
    [string]$SpeechSku = 'S0',
    [switch]$NonInteractive
)

$ErrorActionPreference = 'Stop'

function Read-Required {
    param([string]$Prompt, [string]$Default)
    if ($NonInteractive) {
        throw "Missing required value (interactive prompts disabled): $Prompt"
    }
    if ($Default) {
        $value = Read-Host "$Prompt [$Default]"
        if ([string]::IsNullOrWhiteSpace($value)) { return $Default }
        return $value
    }
    do {
        $value = Read-Host $Prompt
    } while ([string]::IsNullOrWhiteSpace($value))
    return $value
}

# -----------------------------------------------------------------------------
# Pre-flight checks
# -----------------------------------------------------------------------------
Write-Host "==> Multilingual STT Demo — Azure deployment" -ForegroundColor Cyan

if (-not (Get-Command az -ErrorAction SilentlyContinue)) {
    throw "Azure CLI ('az') is not installed. Install: https://aka.ms/installazurecliwindows"
}

# Ensure user is signed in.
$account = az account show 2>$null | ConvertFrom-Json
if (-not $account) {
    Write-Host "You are not signed in to Azure. Running 'az login'..." -ForegroundColor Yellow
    az login | Out-Null
    $account = az account show | ConvertFrom-Json
}

# -----------------------------------------------------------------------------
# Collect parameters
# -----------------------------------------------------------------------------
if (-not $SubscriptionId) {
    $SubscriptionId = Read-Required "Subscription ID to deploy into" $account.id
}
az account set --subscription $SubscriptionId | Out-Null
$account = az account show | ConvertFrom-Json
Write-Host "Using subscription: $($account.name)  ($($account.id))"

if (-not $ResourceGroup) {
    $ResourceGroup = Read-Required "Resource group name" "rg-stt-demo"
}
if (-not $Location) {
    $Location = Read-Required "Azure region" "centralindia"
}
if (-not $NamePrefix) {
    $NamePrefix = Read-Required "Resource name prefix (3-15 lowercase chars)" "sttdemo"
}

if ($NamePrefix -notmatch '^[a-z0-9]{3,15}$') {
    throw "NamePrefix must be 3-15 lowercase letters/numbers. Got: '$NamePrefix'"
}

# -----------------------------------------------------------------------------
# Deploy
# -----------------------------------------------------------------------------
$repoRoot = Split-Path -Parent $PSScriptRoot
$bicepFile = Join-Path $repoRoot 'infra\main.bicep'
if (-not (Test-Path $bicepFile)) {
    throw "Bicep template not found at $bicepFile"
}

Write-Host "==> Ensuring resource group '$ResourceGroup' exists in $Location..." -ForegroundColor Cyan
az group create --name $ResourceGroup --location $Location --output none

Write-Host "==> Deploying Speech resource (this takes ~30s)..." -ForegroundColor Cyan
$deploymentName = "stt-demo-$(Get-Date -Format 'yyyyMMddHHmmss')"
$deploymentJson = az deployment group create `
    --resource-group $ResourceGroup `
    --name $deploymentName `
    --template-file $bicepFile `
    --parameters namePrefix=$NamePrefix location=$Location speechSku=$SpeechSku `
    --output json

if ($LASTEXITCODE -ne 0) {
    throw "Deployment failed. See output above."
}

$deployment = $deploymentJson | ConvertFrom-Json
$speechAccountName = $deployment.properties.outputs.speechAccountName.value
$speechEndpoint = $deployment.properties.outputs.speechEndpoint.value
$speechRegion = $deployment.properties.outputs.speechRegion.value

Write-Host "==> Speech resource provisioned: $speechAccountName ($speechRegion)" -ForegroundColor Green

# -----------------------------------------------------------------------------
# Fetch key and write .env
# -----------------------------------------------------------------------------
Write-Host "==> Retrieving access key..." -ForegroundColor Cyan
$speechKey = az cognitiveservices account keys list `
    --name $speechAccountName --resource-group $ResourceGroup --query key1 -o tsv

if ([string]::IsNullOrWhiteSpace($speechKey)) {
    throw "Failed to retrieve Speech key."
}

$envPath = Join-Path $repoRoot '.env'
$envBackup = "$envPath.bak"
if (Test-Path $envPath) {
    Copy-Item $envPath $envBackup -Force
    Write-Host "Existing .env backed up to .env.bak" -ForegroundColor Yellow
}

$envContent = @"
# Auto-generated by scripts/deploy.ps1 on $(Get-Date -Format 'yyyy-MM-ddTHH:mm:ssK')
AZURE_SPEECH_KEY=$speechKey
AZURE_SPEECH_ENDPOINT=$speechEndpoint
AZURE_SPEECH_API_VERSION=2025-10-15

MAX_UPLOAD_SIZE_MB=25
LOG_LEVEL=INFO
"@
Set-Content -Path $envPath -Value $envContent -Encoding ascii

Write-Host ""
Write-Host "==> Done!" -ForegroundColor Green
Write-Host "  Resource group : $ResourceGroup"
Write-Host "  Speech account : $speechAccountName"
Write-Host "  Endpoint       : $speechEndpoint"
Write-Host "  Region         : $speechRegion"
Write-Host "  Key            : (written to .env, not displayed)"
Write-Host ""
Write-Host "Next steps:" -ForegroundColor Cyan
Write-Host "  1. python -m venv .venv ; .\.venv\Scripts\Activate.ps1"
Write-Host "  2. pip install -r requirements.txt"
Write-Host "  3. uvicorn app.main:app --reload --port 8000"
Write-Host "  4. Open http://localhost:8000/docs"
Write-Host ""
Write-Host "To tear down everything later:" -ForegroundColor Yellow
Write-Host "  az group delete --name $ResourceGroup --yes --no-wait"
