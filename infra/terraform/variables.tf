variable "kubeconfig_path" {
  type        = string
  description = "Path to the kubeconfig file for the homelab cluster."
  default     = "~/.kube/config"
}

variable "kubeconfig_context" {
  type        = string
  description = "kubeconfig context to use. Null uses the current context."
  default     = null
}

variable "namespace" {
  type        = string
  description = "Namespace to create and provision the SQL Server workload into."
  default     = "mx-jobs-insights"
}

variable "app_name" {
  type        = string
  description = "Base name for the SQL Server StatefulSet, Service and Job."
  default     = "mx-jobs-insights-sql"
}

variable "image" {
  type        = string
  description = "SQL Server container image. Matches the version used by CI's mssql-source service container."
  default     = "mcr.microsoft.com/mssql/server:2022-latest"
}

variable "storage_size" {
  type        = string
  description = "Requested size for the SQL Server data volume."
  default     = "5Gi"
}

variable "storage_class_name" {
  type        = string
  description = "StorageClass for the data volume. Null uses the cluster default."
  default     = null
}

variable "db_name" {
  type        = string
  description = "Database that holds the 4-table upstream shape (jobs, job_snapshots, job_enrichments, scrape_runs)."
  default     = "linkedin_jobs"
}

variable "sa_password" {
  type        = string
  description = "SQL Server sa password. Supply via TF_VAR_sa_password, never a literal here."
  sensitive   = true
}

variable "app_login_name" {
  type        = string
  description = "Read-write login used by the app's own ingestion workflow."
  default     = "mx_jobs_app"
}

variable "app_login_password" {
  type        = string
  description = "Password for app_login_name. Supply via TF_VAR_app_login_password, never a literal here."
  sensitive   = true
}

variable "readonly_login_name" {
  type        = string
  description = "Least-privilege read-only login used by the public-facing publish workflow."
  default     = "mx_jobs_readonly"
}

variable "readonly_login_password" {
  type        = string
  description = "Password for readonly_login_name. Supply via TF_VAR_readonly_login_password, never a literal here."
  sensitive   = true
}
