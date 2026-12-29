# saas-cloud-infra

Cloud & system-engineering reference implementation for a multi-tenant FastAPI service: **Docker**, **Kubernetes (Kustomize + HPA)**, **Helm chart**, **Terraform AWS (VPC, ECS Fargate, ALB, RDS PostgreSQL 16, Secrets Manager)**, **Nginx reverse proxy + rate limiting**, **Redis tenant-aware rate limiter**, and **GitHub Actions CI**.

Built by [Ojaswa Mohan Srivastava](https://github.com/shauryaojaswa) as a hands-on infrastructure engineering portfolio project. The application and infrastructure configuration are small enough to read end-to-end in ~15 minutes and test locally without cloud credentials.

## Architecture

```
Internet -> ALB (public subnets) -> ECS Fargate tasks (private subnets, :8000) -> RDS PostgreSQL 16 (private, encrypted)
                                      |
                                      +-> Redis (local compose / app rate-limit checks)
Kubernetes local path: Ingress -> Service (ClusterIP) -> Deployment (2 replicas, non-root, probes, limits) <- HPA (autoscaling/v2, 70% CPU)
```

## What is inside

- `app/` ? FastAPI service (`/healthz`, `/readyz`, `/api/jobs`) with a Redis-backed fixed-window **tenant rate limiter** (atomic Redis `MULTI/EXEC` `INCR` + `EXPIRE NX` + `PTTL` pipeline, Redis Cluster hash tags `{tenant_id}`).
- `Dockerfile` ? multi-stage build, non-root `USER 10001:10001`, container `HEALTHCHECK`.
- `docker-compose.yml` + `nginx/nginx.conf` ? app, Redis 7, Postgres 16, and Nginx with `limit_req_zone` edge rate limiting and reverse-proxy keepalive.
- `k8s/` ? Namespace, ConfigMap, Deployment (RollingUpdate `maxUnavailable: 0`, non-root `securityContext`, `readOnlyRootFilesystem`, resource requests/limits, readiness/liveness probes), Service, Ingress, HorizontalPodAutoscaler (`autoscaling/v2`), `kustomization.yaml`.
- `charts/saas-app/` ? Helm chart (`Chart.yaml`, `values.yaml`, deployment & service templates).
- `terraform/` ? AWS VPC with 2 public + 2 private subnets across 2 AZs, security-group isolation (Postgres 5432 open only to ECS task security group, port 8000 only from ALB SG), ECS Fargate cluster/task/service with ALB target group health checks and CloudWatch logs, encrypted RDS PostgreSQL 16 with `random_password` stored in AWS Secrets Manager (no plaintext passwords in code).
- `tests/` ? pytest suite covering rate-limiter behavior (quota exhaustion, tenant isolation, window rollover, HTTP 429 `Retry-After`) and static validation of Kubernetes, Helm, Terraform (HCL parsed via `python-hcl2`), Dockerfile, Compose, Nginx, and CI workflow.

## Run tests locally (no cloud account needed)

```bash
python -m pip install -r app/requirements.txt -r requirements-dev.txt
python -m pytest tests app -q
```

## Run locally with Docker Compose

```bash
echo "POSTGRES_PASSWORD=change-me-local" > .env
docker compose up --build
curl http://localhost:8080/healthz
```

## Kubernetes dry-run / render

```bash
kubectl kustomize k8s/
helm template demo charts/saas-app
```

## Terraform plan (review costs before applying!)

Terraform targets AWS region `ap-south-1` by default (configurable with `-var="aws_region=..."`). **Applying creates billable AWS resources (ALB, Fargate tasks, RDS). Review `terraform plan` carefully and `terraform destroy` after testing.**

```bash
cd terraform
terraform init
terraform fmt -check
terraform validate
terraform plan
```
