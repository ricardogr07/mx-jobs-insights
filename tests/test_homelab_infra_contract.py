"""Static contract checks for infra/terraform's homelab k8s SQL foundation.

These do not call terraform or kubectl (no cluster is reachable in CI); they
just assert the .tf files carry the pieces the issue requires. terraform fmt
and terraform validate are run separately (see internal/development/homelab-sql.md).
"""

from __future__ import annotations

from pathlib import Path


def test_terraform_root_matches_homelab_sql_contract() -> None:
    main_tf = Path("infra/terraform/main.tf")
    variables_tf = Path("infra/terraform/variables.tf")
    outputs_tf = Path("infra/terraform/outputs.tf")
    versions_tf = Path("infra/terraform/versions.tf")

    assert main_tf.is_file(), "Expected infra/terraform/main.tf to exist."
    assert variables_tf.is_file(), "Expected infra/terraform/variables.tf to exist."
    assert outputs_tf.is_file(), "Expected infra/terraform/outputs.tf to exist."
    assert versions_tf.is_file(), "Expected infra/terraform/versions.tf to exist."

    main_text = main_tf.read_text(encoding="utf-8")
    variables_text = variables_tf.read_text(encoding="utf-8")
    outputs_text = outputs_tf.read_text(encoding="utf-8")
    versions_text = versions_tf.read_text(encoding="utf-8")

    assert "hashicorp/kubernetes" in versions_text
    assert "hashicorp/google" not in versions_text
    assert "hashicorp/azurerm" not in versions_text

    assert "kubernetes_stateful_set_v1" in main_text
    assert "kubernetes_persistent_volume_claim" in main_text or "volume_claim_template" in main_text
    assert "kubernetes_service_v1" in main_text
    assert "kubernetes_secret_v1" in main_text
    assert "kubernetes_job_v1" in main_text
    assert "mcr.microsoft.com/mssql/server" in variables_text

    assert "sa_password" in variables_text
    assert "app_login_password" in variables_text
    assert "readonly_login_password" in variables_text
    assert "sensitive   = true" in variables_text

    assert "app_connection_string" in outputs_text
    assert "readonly_connection_string" in outputs_text
    assert "mssql+pyodbc://" in outputs_text
    assert "svc.cluster.local" in outputs_text


def test_homelab_sql_docs_exist() -> None:
    doc = Path("internal/development/homelab-sql.md")
    assert doc.is_file(), "Expected internal/development/homelab-sql.md to document the required secrets."

    text = doc.read_text(encoding="utf-8")
    assert "MSSQL_SA_PASSWORD" in text
    assert "APP_LOGIN_PASSWORD" in text
    assert "READONLY_LOGIN_PASSWORD" in text


def test_homelab_sql_poc_compose_exists() -> None:
    compose = Path("infra/terraform/poc/docker-compose.yml")
    assert compose.is_file(), (
        "Expected a docker-compose PoC under infra/terraform/poc, substituting for a "
        "kind-cluster dry run where kind is unavailable."
    )

    text = compose.read_text(encoding="utf-8")
    assert "mcr.microsoft.com/mssql/server" in text
    assert "mx_jobs_app" in text
    assert "mx_jobs_readonly" in text
