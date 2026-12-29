import json
from pathlib import Path

import hcl2
import yaml

ROOT = Path(__file__).resolve().parents[1]
K8S = ROOT / "k8s"
TF = ROOT / "terraform"


def _load_docs(path: Path):
    docs = list(yaml.safe_load_all(path.read_text(encoding="utf-8")))
    return [d for d in docs if isinstance(d, dict)]


def test_k8s_manifests_have_security_probes_limits_and_hpa():
    docs = []
    for f in K8S.glob("*.yaml"):
        if f.name == "kustomization.yaml":
            continue
        docs.extend(_load_docs(f))

    kinds = {d["kind"] for d in docs}
    assert {"Namespace", "Deployment", "Service", "Ingress", "HorizontalPodAutoscaler", "ConfigMap"} <= kinds

    dep = next(d for d in docs if d["kind"] == "Deployment")
    pod_spec = dep["spec"]["template"]["spec"]
    assert pod_spec["securityContext"]["runAsNonRoot"] is True
    container = pod_spec["containers"][0]
    assert "readinessProbe" in container and "livenessProbe" in container
    assert int(container["resources"]["limits"]["memory"].rstrip("Mi")) >= 128

    hpa = next(d for d in docs if d["kind"] == "HorizontalPodAutoscaler")
    assert hpa["spec"]["scaleTargetRef"]["name"] == dep["metadata"]["name"]
    assert hpa["spec"]["minReplicas"] >= 2

    # kustomization references only files that exist
    kust = yaml.safe_load((K8S / "kustomization.yaml").read_text(encoding="utf-8"))
    for rel in kust["resources"]:
        assert (K8S / rel).is_file(), f"missing kustomize resource {rel}"


def test_helm_chart_has_templates_and_values():
    chart = yaml.safe_load((ROOT / "charts" / "saas-app" / "Chart.yaml").read_text(encoding="utf-8"))
    vals = yaml.safe_load((ROOT / "charts" / "saas-app" / "values.yaml").read_text(encoding="utf-8"))
    assert chart["apiVersion"] == "v2"
    assert (ROOT / "charts" / "saas-app" / "templates" / "deployment.yaml").is_file()
    assert vals["autoscaling"]["maxReplicas"] >= vals["autoscaling"]["minReplicas"]


def test_terraform_hcl_parses_and_has_no_plaintext_passwords():
    tf_text = "\n".join(p.read_text(encoding="utf-8") for p in TF.glob("*.tf"))
    # Syntax parse each .tf file with python-hcl2
    for p in TF.glob("*.tf"):
        with p.open("r", encoding="utf-8") as fh:
            data = hcl2.load(fh)
        assert isinstance(data, dict)

    assert "resource \"aws_vpc\"" in tf_text
    assert "resource \"aws_ecs_service\"" in tf_text
    assert "resource \"aws_db_instance\"" in tf_text
    assert 'engine                 = "postgres"' in tf_text
    assert "storage_encrypted      = true" in tf_text
    # DB password must come from random_password resource, not a literal string
    assert "password               = random_password.db_password.result" in tf_text
    assert 'password = "' not in tf_text.replace("password               = random_password.db_password.result", "")


def test_dockerfile_and_compose_security():
    dockerfile = (ROOT / "Dockerfile").read_text(encoding="utf-8")
    assert "USER 10001:10001" in dockerfile
    assert "HEALTHCHECK" in dockerfile
    assert "AS builder" in dockerfile

    compose = yaml.safe_load((ROOT / "docker-compose.yml").read_text(encoding="utf-8"))
    for svc in ("app", "redis", "db", "nginx"):
        assert svc in compose["services"]
    assert compose["services"]["db"]["environment"]["POSTGRES_PASSWORD"].startswith("${POSTGRES_PASSWORD")

    nginx = (ROOT / "nginx" / "nginx.conf").read_text(encoding="utf-8")
    assert "limit_req_zone" in nginx and "proxy_pass http://saas_app_upstream;" in nginx


def test_ci_workflow_has_tests_and_no_secrets():
    ci = (ROOT / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8")
    assert "pytest" in ci
    assert "secrets." not in ci
