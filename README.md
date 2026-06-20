# PDF Compressor

A self-hosted PDF compression service. Upload a PDF through the web UI, the
backend shrinks it with Ghostscript, and you download the smaller file —
no third-party upload service, no file leaving your own infrastructure.

## Features

- **Drag-and-drop web UI** — single-page app, no build step, no frameworks
- **Ghostscript-based compression** — `pdfwrite` device at `/ebook` quality
  settings (good size/quality trade-off for everyday documents)
- **Size + savings report** — original size, compressed size, and percentage
  saved returned with every upload
- **Direct download** of the compressed file by ID
- **Dual route surface** — every endpoint is available at both the bare path
  (`/upload`) and the `/api`-prefixed path (`/api/upload`), so the API works
  whether it's hit directly or through the nginx reverse proxy
- **Health checks** at `/health` and `/api/health` for container/K8s probes
- **Kubernetes manifests** for a namespaced, multi-replica production deploy
  with persistent storage, rolling updates, and liveness/readiness probes

## Tech Stack

| Layer | Technology |
|---|---|
| Backend | Python 3.11, FastAPI, Uvicorn |
| PDF compression | Ghostscript (`gs`, invoked as a subprocess) |
| Frontend | Static HTML + vanilla JS + Tailwind CSS (via CDN) |
| Frontend server | nginx (alpine), reverse-proxies `/api/` to the backend |
| Database | PostgreSQL 15 (provisioned in K8s; see [Architecture](docs/ARCHITECTURE.md#known-gaps) for current usage status) |
| Orchestration | Kubernetes manifests (namespace, PV/PVC, Deployments, Services) |
| Containers | Docker (one image per service) |

## Architecture

```
                         ┌─────────────────────────────┐
                         │           Browser            │
                         └───────────────┬──────────────┘
                                          │ HTTP
                                          ▼
                         ┌─────────────────────────────┐
                         │   frontend (nginx + static)  │
                         │   Service: frontend :80      │
                         └───────────────┬──────────────┘
                              static  │  /api/* proxied
                              assets  ▼
                         ┌─────────────────────────────┐
                         │  backend (FastAPI + gs)      │
                         │  Service: backend :8000      │
                         │  - /upload, /api/upload      │
                         │  - /download/{id}             │
                         │  - /health, /api/health      │
                         └───────────────┬──────────────┘
                                          │ subprocess: ghostscript
                                          ▼
                         ┌─────────────────────────────┐
                         │  PVC: pdf-storage-pvc         │
                         │  /data/pdfs/uploads           │
                         │  /data/pdfs/compressed         │
                         └─────────────────────────────┘

                         ┌─────────────────────────────┐
                         │  PostgreSQL 15 (provisioned)  │
                         │  Service: postgres :5432      │
                         │  PVC: postgres-pvc             │
                         └─────────────────────────────┘
```

See [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) for the full request flow,
component breakdown, and known gaps (e.g. Postgres is deployed but not yet
wired into the backend).

## Getting Started

### Prerequisites

- Docker (and Docker Compose, or two `docker run` commands)
- For the Kubernetes path: a cluster (k3s, kind, minikube, etc.) and `kubectl`
- Ghostscript is installed inside the backend container — no host install needed

### Run with Docker (local, no Kubernetes)

```bash
# Build the backend
docker build -t pdf-backend:latest ./backend

# Build the frontend
docker build -t pdf-frontend:v2 ./frontend

# Run the backend (mount a local folder for persistent storage)
docker run -d --name pdf-backend -p 8000:8000 \
  -v "$(pwd)/data/pdfs:/data/pdfs" \
  pdf-backend:latest

# Run the frontend (proxies /api/ to the backend container)
docker run -d --name pdf-frontend -p 8080:80 \
  --link pdf-backend:backend \
  pdf-frontend:v2
```

Open `http://localhost:8080` and drop a PDF onto the page.

> The frontend's nginx config proxies `/api/` to a host named `backend` —
> use `--link` (or a Docker Compose network / K8s Service) so that hostname
> resolves. See [`frontend/nginx.conf`](frontend/nginx.conf).

### Run on Kubernetes

```bash
kubectl apply -f k8s/00-namespace.yaml
kubectl apply -f k8s/01-storage.yaml
kubectl apply -f k8s/02-database.yaml
kubectl apply -f k8s/03-backend.yaml
kubectl apply -f k8s/04-frontend.yaml

kubectl -n pdf-compressor get pods -w
```

The manifests assume the `pdf-backend:latest` and `pdf-frontend:v2` images
are already present on the node (`imagePullPolicy: Never`) — build them
locally first (see Docker section above), or push to a registry and update
the `image:` fields plus `imagePullPolicy` accordingly.

Expose the `frontend` Service (type `LoadBalancer`) however your cluster
supports that — a cloud LB, `kubectl port-forward`, or a NodePort/Ingress if
you adapt the manifest.

```bash
kubectl -n pdf-compressor port-forward svc/frontend 8080:80
```

See [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) for what each manifest
provisions and why.

### Configuration

The backend reads its configuration from environment variables (currently
delivered via the `backend-config` ConfigMap in K8s, or pass them with
`docker run -e`). Copy [`.env.example`](.env.example) as a starting point:

```bash
cp .env.example .env
```

| Variable | Used for | Default in K8s manifest |
|---|---|---|
| `STORAGE_PATH` | Where uploaded/compressed PDFs are written | `/data/pdfs` |
| `DB_HOST` | Postgres host (provisioned, not yet consumed by `main.py`) | `postgres` |
| `DB_USER` | Postgres user | `postgres` |
| `DB_PASS` | Postgres password | — set your own, see note below |
| `DB_NAME` | Postgres database name | `pdfdb` |

> **Security note:** the checked-in `k8s/02-database.yaml` and
> `k8s/03-backend.yaml` manifests currently contain a hardcoded database
> password as a plaintext example value. Treat it as already compromised —
> replace it with your own value and move it into a Kubernetes `Secret`
> before deploying anywhere reachable. See
> [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md#known-gaps) for details.

## API

All endpoints exist at both the bare path and under `/api` (the frontend
calls the `/api` versions through the nginx proxy).

| Method | Path | Description |
|---|---|---|
| `GET` | `/health`, `/api/health` | Liveness/readiness check — `{"status": "ok"}` |
| `POST` | `/upload`, `/api/upload` | Multipart form upload, field name `file`, `.pdf` only |
| `GET` | `/download/{file_id}`, `/api/download/{file_id}` | Streams the compressed PDF |

**Upload response:**

```json
{
  "file_id": "5e2b1c3a-....",
  "original_size": 4831021,
  "compressed_size": 1180432,
  "compression_percent": 75.56,
  "status": "completed"
}
```

**Example with curl:**

```bash
curl -F "file=@input.pdf" http://localhost:8000/upload
curl -o output.pdf http://localhost:8000/download/<file_id>
```

## Project Layout

```
backend/    FastAPI app, Ghostscript compression, Dockerfile
frontend/   Static HTML/JS/Tailwind UI, nginx reverse proxy, Dockerfile
k8s/        Namespace, storage (PV/PVC), Postgres, backend, frontend manifests
docs/       Architecture, sprint log, roadmap
```

## Documentation

- [Architecture](docs/ARCHITECTURE.md)
- [Sprint Log](docs/SPRINT-LOG.md)
- [Roadmap](docs/ROADMAP.md)
