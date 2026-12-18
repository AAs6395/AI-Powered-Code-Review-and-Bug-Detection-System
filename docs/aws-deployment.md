# AWS Production Deployment Guide

## Recommended AWS Architecture

1. **Compute**: AWS ECS Fargate (or EKS) running two services:
   - `codeguard-backend` (FastAPI + Uvicorn workers)
   - `codeguard-frontend` (Nginx serving built React static bundle)
2. **Databases**:
   - **Amazon RDS for PostgreSQL 16** (Multi-AZ in private subnet)
   - **Amazon ElastiCache for Redis 7** (rate limiting & caching)
   - **Qdrant Cloud** or **Qdrant on ECS/EC2** with EBS gp3 persistence (`port 6333`)
3. **Secrets & Networking**:
   - Store `SECRET_KEY`, `DATABASE_URL`, `GEMINI_API_KEY`, `GITHUB_CLIENT_SECRET`, and `GITHUB_WEBHOOK_SECRET` in **AWS Secrets Manager**.
   - Terminate TLS 1.3 at an **Application Load Balancer (ALB)** with ACM certificate.
   - Place RDS, Redis, and Qdrant inside private VPC subnets with security groups permitting ingress only from the ECS task security group.
4. **Sandboxed Test Runner**:
   - Run `sandbox/Dockerfile` on a dedicated isolated Fargate task or rootless Docker/gVisor runner with `--network=none`, read-only rootfs, and strict CPU/memory quotas.

## Quick Deployment Steps (ECS Fargate)

```bash
# 1. Authenticate to ECR
aws ecr get-login-password --region us-east-1 | docker login --username AWS --password-stdin <ACCOUNT_ID>.dkr.ecr.us-east-1.amazonaws.com

# 2. Build & push images
docker build -t codeguard-backend ./backend
docker build -t codeguard-frontend ./frontend
docker tag codeguard-backend:latest <ACCOUNT_ID>.dkr.ecr.us-east-1.amazonaws.com/codeguard-backend:latest
docker tag codeguard-frontend:latest <ACCOUNT_ID>.dkr.ecr.us-east-1.amazonaws.com/codeguard-frontend:latest
docker push <ACCOUNT_ID>.dkr.ecr.us-east-1.amazonaws.com/codeguard-backend:latest
docker push <ACCOUNT_ID>.dkr.ecr.us-east-1.amazonaws.com/codeguard-frontend:latest

# 3. Run database migrations
alembic upgrade head
```
