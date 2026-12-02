#!/bin/bash
# Track 1: give the Container App the Cosmos DB endpoint and key.
# The key is stored as a Container Apps *secret* and referenced by the env var (secretref),
# so it never appears as a plain environment value in the portal or in git.
# Run in Azure Cloud Shell after `az cosmosdb create` has finished.
set -euo pipefail
RG=cs345-speech-rg
APP=${APP:-mmb-ottodh23}
COSMOS=${COSMOS:-mmb-ottodh23-cosmos}

ENDPOINT=$(az cosmosdb show -n "$COSMOS" -g "$RG" --query documentEndpoint -o tsv)
KEY=$(az cosmosdb keys list -n "$COSMOS" -g "$RG" --query primaryMasterKey -o tsv)

az containerapp secret set -n "$APP" -g "$RG" --secrets cosmos-key="$KEY" --output none
az containerapp update -n "$APP" -g "$RG" \
  --set-env-vars COSMOS_ENDPOINT="$ENDPOINT" COSMOS_KEY=secretref:cosmos-key \
  --query "properties.latestRevisionName" -o tsv
echo "Cosmos DB connected: $ENDPOINT (key stored as Container Apps secret 'cosmos-key')"
