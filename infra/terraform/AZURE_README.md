# Azure SQL Foundation

The active Terraform root provisions the Azure landing zone for `mx-jobs-insights`:

- Azure resource group in `eastus` by default
- Azure SQL logical server with TLS 1.2
- Serverless `GP_S_Gen5_1` database with 32 GB maximum size
- 60-minute auto-pause and local backup redundancy
- Azure services firewall access plus one operator IPv4 rule
- Read-write and read-only contained database users

The existing GCP runtime and resources are outside this issue. This root does not destroy them.

## Prerequisites

- Terraform `1.8.0` or newer
- Azure CLI
- Azure subscription access
- A public IPv4 address for the machine running `terraform apply`

Authenticate and select the subscription:

```powershell
az login
az account set --subscription <subscription-id>
```

## Required Inputs

Set these through environment variables or an ignored `terraform.tfvars` file:

```powershell
$env:TF_VAR_azure_subscription_id = "<subscription-id>"
$env:TF_VAR_azure_sql_server_name = "mx-jobs-insights-sql-2026"
$env:TF_VAR_azure_sql_admin_password = "<strong-admin-password>"
$env:TF_VAR_azure_sql_operator_ip = "<public-ipv4>"
```

The app and read-only usernames have safe defaults. Override them only when required.

## Validate, Plan, Apply

```powershell
terraform init
terraform fmt -check -recursive
terraform validate
terraform plan
terraform apply
```

Terraform generates the app and read-only passwords. Preserve the local state file; it contains credentials despite sensitive output masking.

## Post-Apply Checklist

1. Open the database in the Azure Portal.
2. Enable the Azure SQL Database free offer under **Compute + storage**.
3. Select auto-pause when the monthly free allowance is exhausted.
4. Confirm the serverless and auto-pause settings.
5. Copy the sensitive connection-string outputs into the approved GitHub repository secrets:
   - `AZURE_SQL_APP_CONNECTION_STRING`
   - `AZURE_SQL_READONLY_CONNECTION_STRING`

Retrieve outputs without displaying them in Terraform plans:

```powershell
terraform output -raw azure_sql_app_connection_string
terraform output -raw azure_sql_readonly_connection_string
```

## Outputs

- `azure_resource_group_name`
- `azure_sql_server_fqdn`
- `azure_sql_database_name`
- `azure_sql_admin_login`
- `azure_sql_app_login`
- `azure_sql_readonly_login`
- `azure_sql_app_login_password`
- `azure_sql_readonly_login_password`
- `azure_sql_app_connection_string`
- `azure_sql_readonly_connection_string`

All password and connection-string outputs are marked sensitive.

## Rollback

Do not run `terraform destroy` as part of routine validation. Review the plan, back up required data, and obtain explicit approval before removing the resource group.
