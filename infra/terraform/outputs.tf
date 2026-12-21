locals {
  sql_host = "${kubernetes_service_v1.sql.metadata[0].name}.${kubernetes_namespace_v1.this.metadata[0].name}.svc.cluster.local"
}

output "app_connection_string" {
  description = "Read-write mssql+pyodbc connection string for the app's own ingestion workflow. Set MX_JOBS_MSSQL_URL to this."
  value       = "mssql+pyodbc://${var.app_login_name}:${var.app_login_password}@${local.sql_host}:1433/${var.db_name}?driver=ODBC+Driver+18+for+SQL+Server&TrustServerCertificate=yes"
  sensitive   = true
}

output "readonly_connection_string" {
  description = "Read-only mssql+pyodbc connection string for the public-facing publish workflow."
  value       = "mssql+pyodbc://${var.readonly_login_name}:${var.readonly_login_password}@${local.sql_host}:1433/${var.db_name}?driver=ODBC+Driver+18+for+SQL+Server&TrustServerCertificate=yes"
  sensitive   = true
}

output "sql_service_dns_name" {
  description = "In-cluster DNS name of the SQL Server Service, for building connection strings outside Terraform."
  value       = local.sql_host
}
