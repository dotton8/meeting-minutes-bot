#!/bin/bash
# Track 2: let GitHub Actions deploy to Azure with OpenID Connect (no stored passwords).
#   1. Entra app registration + service principal for the deploy job
#   2. Contributor role scoped to the project's resource group only
#   3. Federated credential that trusts ONLY pushes to main of dotton8/meeting-minutes-bot
#   4. GitHub secrets with the three IDs (IDs, not passwords)
# Run in Azure Cloud Shell after `gh auth login`. Safe to re-run.
set -euo pipefail
RG=cs345-speech-rg
REPO=dotton8/meeting-minutes-bot
NAME=gh-meeting-minutes-bot-deploy

SUB=$(az account show --query id -o tsv)
TENANT=$(az account show --query tenantId -o tsv)

APP_ID=$(az ad app list --display-name "$NAME" --query "[0].appId" -o tsv)
if [ -z "$APP_ID" ]; then
  APP_ID=$(az ad app create --display-name "$NAME" --query appId -o tsv)
fi
az ad sp show --id "$APP_ID" --output none 2>/dev/null || az ad sp create --id "$APP_ID" --output none

# New service principals can take a few seconds to replicate before a role can be assigned.
for i in 1 2 3 4 5 6; do
  az role assignment create --assignee "$APP_ID" --role Contributor \
    --scope "/subscriptions/$SUB/resourceGroups/$RG" --output none && break
  echo "Waiting for the service principal to replicate..."; sleep 10
done

if ! az ad app federated-credential list --id "$APP_ID" --query "[?name=='github-main']" -o tsv | grep -q .; then
  az ad app federated-credential create --id "$APP_ID" --parameters "{
    \"name\": \"github-main\",
    \"issuer\": \"https://token.actions.githubusercontent.com\",
    \"subject\": \"repo:$REPO:ref:refs/heads/main\",
    \"audiences\": [\"api://AzureADTokenExchange\"]
  }" --output none
fi

gh secret set AZURE_CLIENT_ID --body "$APP_ID" -R "$REPO"
gh secret set AZURE_TENANT_ID --body "$TENANT" -R "$REPO"
gh secret set AZURE_SUBSCRIPTION_ID --body "$SUB" -R "$REPO"
echo "OIDC ready: app $NAME ($APP_ID) can deploy to $RG from $REPO main only."
