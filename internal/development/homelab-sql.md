# Homelab SQL Infrastructure

## Scope

`infra/terraform/` provisions SQL Server for mx-jobs-insights on a homelab k8s
cluster: a StatefulSet, PersistentVolumeClaim, ClusterIP Service, and a
one-off Job that creates an admin login (`sa`, built into the image) plus two
application logins once the StatefulSet is ready.

This replaces the earlier GCP stack (removed in
[ricardogr07/mx-jobs-insights#8](https://github.com/ricardogr07/mx-jobs-insights/issues/8))
and an Azure SQL plan that was rescoped to homelab k8s before any Azure
resource existed. See
[ricardogr07/mx-jobs-insights#7](https://github.com/ricardogr07/mx-jobs-insights/issues/7).

Applying this against a real cluster is gated on
[ricardogr07/forja#113](https://github.com/ricardogr07/forja#113) (the homelab
cluster existing). Until that lands, this directory is validated with
`terraform fmt` and `terraform validate` only.

## Required secrets

Terraform does not generate or store passwords; it reads them from
Terraform variables backed by environment variables, and writes them into a
single k8s Secret (`<app_name>-credentials`, default
`mx-jobs-insights-sql-credentials`) that the StatefulSet and provisioning Job
both read from. Nothing is hardcoded in the `.tf` files and no Azure Key
Vault is involved.

Set these before running `terraform plan`/`apply` against a real cluster:

| Terraform variable | Env var | k8s Secret key |
| --- | --- | --- |
| `sa_password` | `TF_VAR_sa_password` | `MSSQL_SA_PASSWORD` |
| `app_login_password` | `TF_VAR_app_login_password` | `APP_LOGIN_PASSWORD` |
| `readonly_login_password` | `TF_VAR_readonly_login_password` | `READONLY_LOGIN_PASSWORD` |

## Logins

- `sa`: SQL Server built-in admin, password from `MSSQL_SA_PASSWORD`.
- `mx_jobs_app` (default; see `var.app_login_name`): `db_datareader`,
  `db_datawriter`, `db_ddladmin` on the app database, so the app's own
  ingestion workflow can create its schema on first write.
- `mx_jobs_readonly` (default; see `var.readonly_login_name`):
  `db_datareader` only, for the public-facing publish workflow.

## Outputs

`outputs.tf` exposes `app_connection_string` (read-write,
`mx_jobs_app`) and `readonly_connection_string` (read-only,
`mx_jobs_readonly`), both `mssql+pyodbc://` URLs pointed at the in-cluster
Service DNS name (`sql_service_dns_name`), matching the format
`MX_JOBS_MSSQL_URL` expects
(see `internal/development/source-data-contract.md`). Both outputs are
marked `sensitive`.

## Validating without a live cluster

```
cd infra/terraform
terraform init -backend=false
terraform fmt -check
terraform validate
```

`terraform plan`/`apply` need a reachable cluster and are deferred until
forja#113. In the meantime, `infra/terraform/poc/docker-compose.yml`
reproduces the same workload shape (SQL Server image, named volume, admin
login plus the two application logins with the same grants) so the
login/permission logic can be exercised with plain Docker:

```
cd infra/terraform/poc
MSSQL_SA_PASSWORD=... APP_LOGIN_PASSWORD=... READONLY_LOGIN_PASSWORD=... \
  docker compose up -d mssql
MSSQL_SA_PASSWORD=... APP_LOGIN_PASSWORD=... READONLY_LOGIN_PASSWORD=... \
  docker compose run --rm provision-logins
```

This PoC is a stand-in for a kind-cluster dry run, not a real Terraform/k8s
run; it does not touch Terraform state or the kubernetes provider.
