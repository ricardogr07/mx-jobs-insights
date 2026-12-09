# Azure Terraform Foundation Handoff

**Date:** 2026-08-19  
**Repository:** `mx-jobs-insights`  
**Scope:** Continue issue 7 Azure Terraform foundation work.

## Current State

- Terraform foundation exists under `infra/terraform/`.
- Incident publication fixes and Azure changes are present in the worktree.
- Changes are unstaged. No commit, push, PR, or Terraform apply was performed.
- Terraform validation is blocked: the Windows Terraform shim is broken, and Chocolatey installation failed because of permissions and a package lock.
- Azure validation is blocked: Azure CLI is not authenticated.
- No required `TF_VAR_` inputs are set.

## Decisions Already Set

- Validation scope: `fmt`, `init -backend=false`, `validate`, `plan`.
- Apply remains out of scope until explicit approval.
- Azure region: `eastus`.
- Resource group: `mx-jobs-insights-rg`.
- Database: `mx-jobs-insights`.
- SQL administrator login: default `sqladmin`.
- SQL server name: unique lowercase name, supplied by operator.

## Required Operator Inputs

Provide these locally. Do not commit them.

```powershell
$env:TF_VAR_azure_subscription_id = "<subscription-id>"
$env:TF_VAR_azure_sql_server_name = "<unique-lowercase-server-name>"
$env:TF_VAR_azure_sql_admin_password = "<secure-password>"
$env:TF_VAR_azure_sql_operator_ip = "<public-ipv4>"
```

Password requirements: at least 12 characters. Use a secret manager or session environment variable.

## Resume Steps

1. Install or expose a working Terraform 1.8.x binary. Verify:

   ```powershell
   terraform version
   ```

2. Authenticate Azure CLI with the intended subscription:

   ```powershell
   $env:AZURE_CONFIG_DIR = Join-Path $env:TEMP "mx-jobs-azure-config"
   az login
   az account set --subscription "<subscription-id>"
   az account show
   ```

3. Set the required `TF_VAR_` values above.

4. Run the non-destructive Terraform checks:

   ```powershell
   terraform -chdir=infra/terraform fmt -check
   terraform -chdir=infra/terraform init -backend=false
   terraform -chdir=infra/terraform validate
   terraform -chdir=infra/terraform plan
   ```

5. Review the plan for resource names, region, firewall scope, SKU, and generated SQL credentials.

6. Stop for explicit approval before any `terraform apply`.

## Files To Review

- `infra/terraform/main.tf`
- `infra/terraform/variables.tf`
- `infra/terraform/outputs.tf`
- `infra/terraform/versions.tf`
- `infra/terraform/AZURE_README.md`
- `internal/development/cloud-deployment.md`

## Acceptance Criteria

- Terraform `fmt -check` passes.
- Terraform initializes without a backend.
- Terraform configuration validates.
- Terraform plan completes with the intended subscription and no unexpected resources.
- No secrets enter Git history.
- No apply occurs without explicit user approval.

## Known Unrelated Blockers

- Full reporting tests hang at an existing chart/export test.
- `mkdocs build --strict` reports pre-existing missing generated HTML links.
