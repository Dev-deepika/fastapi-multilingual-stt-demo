// =============================================================================
// Multilingual Speech-to-Text Demo — Infrastructure
// -----------------------------------------------------------------------------
// Deploys an Azure AI Speech (Cognitive Services) account configured for the
// Fast Transcription API. Use the emitted `speechEndpoint` + `speechKey` (read
// from KV / `az` CLI) to populate the FastAPI app's `.env` file.
//
// NOTE: This template is intentionally generic. No tenant-specific names,
// subscription IDs, or hostnames are baked in. All identifying values are
// parameters.
// =============================================================================

@description('Short prefix used to name resources. Lowercase letters/numbers, 3-15 chars.')
@minLength(3)
@maxLength(15)
param namePrefix string

@description('Azure region for the Speech resource. Pick one close to your users for low latency.')
@allowed([
  'centralindia'
  'southindia'
  'eastus'
  'eastus2'
  'westus2'
  'westeurope'
  'northeurope'
  'southeastasia'
  'uaenorth'
  'australiaeast'
])
param location string = 'centralindia'

@description('Speech SKU. S0 = Standard (required for Fast Transcription API). F0 = Free (limited, no Fast Transcription).')
@allowed([
  'S0'
  'F0'
])
param speechSku string = 'S0'

@description('Whether to disable local (key-based) auth. Set true for Entra-ID-only access via managed identity.')
param disableLocalAuth bool = false

@description('Resource tags applied to every deployed resource.')
param tags object = {
  workload: 'multilingual-stt-demo'
  iac: 'bicep'
}

// -----------------------------------------------------------------------------
// Unique suffix to avoid global-name collisions for the custom subdomain.
// -----------------------------------------------------------------------------
var uniqueSuffix = toLower(uniqueString(resourceGroup().id, namePrefix))
var speechAccountName = toLower('${namePrefix}-speech-${substring(uniqueSuffix, 0, 5)}')

resource speech 'Microsoft.CognitiveServices/accounts@2024-10-01' = {
  name: speechAccountName
  location: location
  tags: tags
  kind: 'SpeechServices'
  sku: {
    name: speechSku
  }
  identity: {
    type: 'SystemAssigned'
  }
  properties: {
    customSubDomainName: speechAccountName
    publicNetworkAccess: 'Enabled'
    disableLocalAuth: disableLocalAuth
  }
}

// -----------------------------------------------------------------------------
// Outputs — used by the deploy scripts to populate the app's .env file.
// The KEY itself is intentionally NOT emitted as an output (treat as secret;
// fetch with `az cognitiveservices account keys list`).
// -----------------------------------------------------------------------------
output speechAccountName string = speech.name
output speechEndpoint string = 'https://${speech.name}.cognitiveservices.azure.com'
output speechResourceId string = speech.id
output speechRegion string = location
output speechSku string = speechSku
