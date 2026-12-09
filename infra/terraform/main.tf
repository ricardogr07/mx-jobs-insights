locals {
  azure_sql_server_host = "${var.azure_sql_server_name}.database.windows.net"
}

resource "azurerm_resource_group" "main" {
  name     = var.azure_resource_group_name
  location = var.azure_location
}

resource "azurerm_mssql_server" "main" {
  name                         = var.azure_sql_server_name
  resource_group_name          = azurerm_resource_group.main.name
  location                     = azurerm_resource_group.main.location
  version                      = "12.0"
  administrator_login          = var.azure_sql_admin_login
  administrator_login_password = var.azure_sql_admin_password
  minimum_tls_version          = "1.2"

  tags = {
    project = "mx-jobs-insights"
  }
}

resource "azurerm_mssql_firewall_rule" "allow_azure_services" {
  name             = "AllowAzureServices"
  server_id        = azurerm_mssql_server.main.id
  start_ip_address = "0.0.0.0"
  end_ip_address   = "0.0.0.0"
}

resource "azurerm_mssql_firewall_rule" "operator" {
  name             = "AllowTerraformOperator"
  server_id        = azurerm_mssql_server.main.id
  start_ip_address = var.azure_sql_operator_ip
  end_ip_address   = var.azure_sql_operator_ip
}

resource "azurerm_mssql_database" "main" {
  name           = var.azure_sql_database_name
  server_id      = azurerm_mssql_server.main.id
  collation      = "SQL_Latin1_General_CP1_CI_AS"
  sku_name       = "GP_S_Gen5_1"
  max_size_gb    = 32
  min_capacity   = 0.5
  zone_redundant = false

  auto_pause_delay_in_minutes = 60
  storage_account_type        = "Local"

  tags = {
    project = "mx-jobs-insights"
  }
}

resource "random_password" "app_login" {
  length  = 32
  special = true
}

resource "random_password" "readonly_login" {
  length  = 32
  special = true
}

resource "mssql_user" "app" {
  server {
    host = local.azure_sql_server_host

    login {
      username = var.azure_sql_admin_login
      password = var.azure_sql_admin_password
    }
  }

  database = azurerm_mssql_database.main.name
  username = var.azure_sql_app_login
  password = random_password.app_login.result
  roles    = ["db_datareader", "db_datawriter"]

  depends_on = [azurerm_mssql_database.main, azurerm_mssql_firewall_rule.operator]
}

resource "mssql_user" "readonly" {
  server {
    host = local.azure_sql_server_host

    login {
      username = var.azure_sql_admin_login
      password = var.azure_sql_admin_password
    }
  }

  database = azurerm_mssql_database.main.name
  username = var.azure_sql_readonly_login
  password = random_password.readonly_login.result
  roles    = ["db_datareader"]

  depends_on = [azurerm_mssql_database.main, azurerm_mssql_firewall_rule.operator]
}
