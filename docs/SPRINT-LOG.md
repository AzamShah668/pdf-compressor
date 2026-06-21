---
title: Sprint Log
project: pdf-compressor
status: living document
last_updated: 2026-06-20
---

# Sprint Log

This log reconstructs delivered work from the current state of the
repository (single squashed history at time of writing). Each sprint lists
what was actually shipped, verified against the code, plus what's still
open.

## Sprint 1 — Build (DONE)

**Goal:** A working end-to-end PDF compression flow — upload a PDF in a
browser, compress it server-side, download the smaller file.

**Delivered ✓**
- FastAPI backend (`backend/main.py`) with `/upload`, `/download/{file_id}`,
  and `/health` endpoints, each duplicated under an `/api/` prefix for
  proxy compatibility.
- Ghostscript-based compression (`gs -dPDFSETTINGS=/ebook`) invoked as a
  subprocess with a 120s timeout and pass/fail detection via exit code +
  output file existence.
- UUID-based file naming and a fixed `uploads/` / `compressed/` directory
  layout under `STORAGE_PATH`.
- Static single-page frontend (`frontend/index.html`) — drag-and-drop or
  click-to-browse upload, progress indicator, success panel with
  original/compressed size and percentage saved, error panel for failures.
- CORS enabled permissively so the frontend can call the API during local
  development.

**Open**
- No automated tests (unit or integration) for the compression logic or
  API routes.
- No file-type/content validation beyond checking the `.pdf` filename
  suffix — a renamed non-PDF file would be accepted and passed to
  Ghostscript.
- No cleanup of uploaded/compressed files after download.

## Sprint 2 — Containerize + K8s (DONE)

**Goal:** Package the app into containers and deploy it as a
production-shaped, multi-replica service on Kubernetes.

**Delivered ✓**
- `backend/Dockerfile` — `python:3.11-slim` base, installs `ghostscript`,
  `postgresql-client`, and `netcat-traditional` (the latter two only used
  for the init-container DB wait-check and future DB connectivity).
- `frontend/Dockerfile` — `nginx:alpine` base serving the static HTML and
  a custom `nginx.conf` reverse-proxying `/api/` to the backend Service.
- Namespaced Kubernetes manifests (`k8s/00`–`04`):
  - Dedicated `pdf-compressor` namespace.
  - PV/PVC pair for shared PDF storage (`hostPath`, 10Gi) and a separate
    PV/PVC for Postgres data (`hostPath`, 5Gi).
  - PostgreSQL 15 Deployment + Service with a `pg_isready` liveness probe.
  - Backend Deployment: 2 replicas, rolling updates with
    `maxUnavailable: 0`, an init container that blocks until Postgres is
    reachable, liveness/readiness probes against `/health`, resource
    requests/limits.
  - Frontend Deployment: 2 replicas, rolling updates, liveness probe
    against `/`, resource requests/limits, `LoadBalancer` Service.
- Documented assumption that images are built locally and loaded directly
  onto the cluster node (`imagePullPolicy: Never`).

**Open**
- Postgres is deployed and gated on at backend startup, but the backend
  never connects to it — dead infrastructure until Sprint 3 wires it up
  (or it gets removed).
- Database password is hardcoded in plaintext in the manifests
  (`k8s/02-database.yaml`, `k8s/03-backend.yaml`) — needs to move to a
  Kubernetes `Secret` before any non-local deployment.
- `hostPath` PVs only work on a single-node cluster; `pdf-storage-pv`
  additionally claims `ReadWriteMany`, which most `hostPath` provisioners
  don't honor across nodes.
- No Ingress — the frontend Service is `LoadBalancer`, which requires a
  cloud provider or a local LB implementation (e.g. `kube-vip`, `metallb`)
  to actually get an external IP; otherwise it stays `<pending>`.
- No CI/CD — image builds and `kubectl apply` are manual steps today.

## Sprint 3 (PLANNED)

Tentative scope for the next iteration — not yet started, no code exists
for these items:

- Wire the backend to PostgreSQL: persist upload metadata (file_id,
  original/compressed size, timestamp) instead of leaving Postgres idle.
- Move `DB_PASS` (and any other secrets) into a Kubernetes `Secret`,
  referenced via `secretKeyRef`; rotate the currently-committed password.
- Add a cleanup/retention job (CronJob or TTL logic) for files in
  `STORAGE_PATH` so storage doesn't grow unbounded.
- Add automated tests for the compression pipeline and API contract.
- Replace `hostPath` PVs with a real networked storage class for
  multi-node clusters, or document the single-node assumption explicitly
  in the manifests.
- Add an Ingress manifest as an alternative to `LoadBalancer` for clusters
  without a cloud/LB integration.
- Reconcile `AGENTS.md`'s stated stack (React/Vite, pikepdf/pdf-lib) with
  the actual implementation, or update the code to match the original
  brief — whichever direction the project actually wants to go.
