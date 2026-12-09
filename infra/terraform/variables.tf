variable "azure_subscription_id" {
  type        = string
  description = "Azure subscription ID used for the foundation."

  validation {
    condition     = can(regex("^[0-9a-fA-F-]{36}$", var.azure_subscription_id))
    error_message = "azure_subscription_id must be a subscription GUID."
  }
}

variable "azure_location" {
  type        = string
  description = "Azure region for the SQL foundation."
  default     = "eastus"
}

variable "azure_resource_group_name" {
  type        = string
  description = "Resource group name for the Azure SQL foundation."
  default     = "mx-jobs-insights-rg"
}

variable "azure_sql_server_name" {
  type        = string
  description = "Globally unique Azure SQL logical server name."

  validation {
    condition     = can(regex("^[a-z0-9-]{1,63}$", var.azure_sql_server_name))
    error_message = "azure_sql_server_name must contain only lowercase letters, numbers, and hyphens."
  }
}

variable "azure_sql_database_name" {
  type        = string
  description = "Azure SQL database name."
  default     = "mx-jobs-insights"
}

variable "azure_sql_admin_login" {
  type        = string
  description = "SQL server administrator login name."
  default     = "sqladmin"
}

variable "azure_sql_admin_password" {
  type        = string
  description = "SQL server administrator password. Provide through TF_VAR_azure_sql_admin_password."
  sensitive   = true

  validation {
    condition     = length(var.azure_sql_admin_password) >= 12
    error_message = "azure_sql_admin_password must contain at least 12 characters."
  }
}

variable "azure_sql_operator_ip" {
  type        = string
  description = "Public IPv4 address allowed to reach Azure SQL during Terraform apply."

  validation {
    condition     = can(cidrhost("${var.azure_sql_operator_ip}/32", 0))
    error_message = "azure_sql_operator_ip must be a valid public IPv4 address."
  }
}

variable "azure_sql_app_login" {
  type        = string
  description = "Contained database user with read-write application access."
  default     = "mx_jobs_app"
}

variable "azure_sql_readonly_login" {
  type        = string
  description = "Contained database user with read-only application access."
  default     = "mx_jobs_readonly"
}
