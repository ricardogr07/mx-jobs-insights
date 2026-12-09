output "azure_resource_group_name" {
  value       = azurerm_resource_group.main.name
  description = "Azure resource group name."
}

output "azure_sql_server_fqdn" {
  value       = azurerm_mssql_server.main.fully_qualified_domain_name
  description = "Azure SQL server fully qualified domain name."
}

output "azure_sql_database_name" {
  value       = azurerm_mssql_database.main.name
  description = "Azure SQL database name."
}

output "azure_sql_admin_login" {
  value       = var.azure_sql_admin_login
  description = "Azure SQL administrator login name."
}

output "azure_sql_app_login" {
  value       = var.azure_sql_app_login
  description = "Read-write contained database user name."
}

output "azure_sql_readonly_login" {
  value       = var.azure_sql_readonly_login
  description = "Read-only contained database user name."
}

output "azure_sql_app_login_password" {
  value       = random_password.app_login.result
  description = "Generated read-write database user password."
  sensitive   = true
}

output "azure_sql_readonly_login_password" {
  value       = random_password.readonly_login.result
  description = "Generated read-only database user password."
  sensitive   = true
}

output "azure_sql_app_connection_string" {
  value = format(
    "Server=tcp:%s,1433;Initial Catalog=%s;Persist Security Info=False;User ID=%s;Password=%s;MultipleActiveResultSets=False;Encrypt=True;TrustServerCertificate=False;Connection Timeout=30;",
    azurerm_mssql_server.main.fully_qualified_domain_name,
    azurerm_mssql_database.main.name,
    var.azure_sql_app_login,
    random_password.app_login.result,
  )
  description = "Read-write Azure SQL connection string."
  sensitive   = true
}

output "azure_sql_readonly_connection_string" {
  value = format(
    "Server=tcp:%s,1433;Initial Catalog=%s;Persist Security Info=False;User ID=%s;Password=%s;MultipleActiveResultSets=False;Encrypt=True;TrustServerCertificate=False;Connection Timeout=30;",
    azurerm_mssql_server.main.fully_qualified_domain_name,
    azurerm_mssql_database.main.name,
    var.azure_sql_readonly_login,
    random_password.readonly_login.result,
  )
  description = "Read-only Azure SQL connection string."
  sensitive   = true
}
