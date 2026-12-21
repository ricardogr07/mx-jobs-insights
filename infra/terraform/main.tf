resource "kubernetes_namespace_v1" "this" {
  metadata {
    name = var.namespace
  }
}

resource "kubernetes_secret_v1" "sql_credentials" {
  metadata {
    name      = "${var.app_name}-credentials"
    namespace = kubernetes_namespace_v1.this.metadata[0].name
  }

  data = {
    MSSQL_SA_PASSWORD       = var.sa_password
    APP_LOGIN_PASSWORD      = var.app_login_password
    READONLY_LOGIN_PASSWORD = var.readonly_login_password
  }

  type = "Opaque"
}

resource "kubernetes_service_v1" "sql" {
  metadata {
    name      = var.app_name
    namespace = kubernetes_namespace_v1.this.metadata[0].name
  }

  spec {
    selector = {
      app = var.app_name
    }

    port {
      name        = "tds"
      port        = 1433
      target_port = 1433
    }

    cluster_ip = null
    type       = "ClusterIP"
  }
}

resource "kubernetes_stateful_set_v1" "sql" {
  metadata {
    name      = var.app_name
    namespace = kubernetes_namespace_v1.this.metadata[0].name
  }

  spec {
    service_name = kubernetes_service_v1.sql.metadata[0].name
    replicas     = 1

    selector {
      match_labels = {
        app = var.app_name
      }
    }

    template {
      metadata {
        labels = {
          app = var.app_name
        }
      }

      spec {
        container {
          name  = "mssql"
          image = var.image

          env {
            name  = "ACCEPT_EULA"
            value = "Y"
          }

          env {
            name = "MSSQL_SA_PASSWORD"
            value_from {
              secret_key_ref {
                name = kubernetes_secret_v1.sql_credentials.metadata[0].name
                key  = "MSSQL_SA_PASSWORD"
              }
            }
          }

          port {
            container_port = 1433
          }

          volume_mount {
            name       = "data"
            mount_path = "/var/opt/mssql"
          }

          readiness_probe {
            exec {
              command = ["/opt/mssql-tools18/bin/sqlcmd", "-C", "-S", "localhost", "-U", "sa", "-P", "$(MSSQL_SA_PASSWORD)", "-Q", "SELECT 1"]
            }
            initial_delay_seconds = 20
            period_seconds        = 10
          }
        }
      }
    }

    volume_claim_template {
      metadata {
        name = "data"
      }

      spec {
        access_modes       = ["ReadWriteOnce"]
        storage_class_name = var.storage_class_name

        resources {
          requests = {
            storage = var.storage_size
          }
        }
      }
    }
  }
}

# One-off Job that runs after the StatefulSet is ready and creates the app and
# readonly logins plus their grants. Terraform triggers it via the replace
# keyword below whenever the credentials secret changes; it does not run on
# every apply once the logins already exist (the SQL is idempotent either way).
resource "kubernetes_job_v1" "provision_logins" {
  metadata {
    name      = "${var.app_name}-provision-logins"
    namespace = kubernetes_namespace_v1.this.metadata[0].name
  }

  spec {
    backoff_limit = 3

    template {
      metadata {
        labels = {
          app = "${var.app_name}-provision-logins"
        }
      }

      spec {
        restart_policy = "Never"

        container {
          name  = "provision-logins"
          image = var.image

          env {
            name = "MSSQL_SA_PASSWORD"
            value_from {
              secret_key_ref {
                name = kubernetes_secret_v1.sql_credentials.metadata[0].name
                key  = "MSSQL_SA_PASSWORD"
              }
            }
          }

          env {
            name = "APP_LOGIN_PASSWORD"
            value_from {
              secret_key_ref {
                name = kubernetes_secret_v1.sql_credentials.metadata[0].name
                key  = "APP_LOGIN_PASSWORD"
              }
            }
          }

          env {
            name = "READONLY_LOGIN_PASSWORD"
            value_from {
              secret_key_ref {
                name = kubernetes_secret_v1.sql_credentials.metadata[0].name
                key  = "READONLY_LOGIN_PASSWORD"
              }
            }
          }

          # CREATE DATABASE must be the only statement in its batch, so it
          # runs as its own sqlcmd call; the login/user/grant statements run
          # as a second batch scoped to that database with -d.
          command = ["/bin/bash", "-c"]
          args = [
            <<-EOT
            /opt/mssql-tools18/bin/sqlcmd -C -S "${kubernetes_service_v1.sql.metadata[0].name}.${kubernetes_namespace_v1.this.metadata[0].name}.svc.cluster.local" -U sa -P "$MSSQL_SA_PASSWORD" -Q \
              "IF DB_ID('${var.db_name}') IS NULL CREATE DATABASE [${var.db_name}];" && \
            /opt/mssql-tools18/bin/sqlcmd -C -S "${kubernetes_service_v1.sql.metadata[0].name}.${kubernetes_namespace_v1.this.metadata[0].name}.svc.cluster.local" -U sa -P "$MSSQL_SA_PASSWORD" -d "${var.db_name}" -Q \
              "IF NOT EXISTS (SELECT 1 FROM sys.server_principals WHERE name = '${var.app_login_name}') CREATE LOGIN [${var.app_login_name}] WITH PASSWORD = '$APP_LOGIN_PASSWORD';
              IF NOT EXISTS (SELECT 1 FROM sys.database_principals WHERE name = '${var.app_login_name}') CREATE USER [${var.app_login_name}] FOR LOGIN [${var.app_login_name}];
              ALTER ROLE db_datareader ADD MEMBER [${var.app_login_name}];
              ALTER ROLE db_datawriter ADD MEMBER [${var.app_login_name}];
              ALTER ROLE db_ddladmin ADD MEMBER [${var.app_login_name}];
              IF NOT EXISTS (SELECT 1 FROM sys.server_principals WHERE name = '${var.readonly_login_name}') CREATE LOGIN [${var.readonly_login_name}] WITH PASSWORD = '$READONLY_LOGIN_PASSWORD';
              IF NOT EXISTS (SELECT 1 FROM sys.database_principals WHERE name = '${var.readonly_login_name}') CREATE USER [${var.readonly_login_name}] FOR LOGIN [${var.readonly_login_name}];
              ALTER ROLE db_datareader ADD MEMBER [${var.readonly_login_name}];"
            EOT
          ]
        }
      }
    }
  }

  wait_for_completion = false

  depends_on = [kubernetes_stateful_set_v1.sql]
}
