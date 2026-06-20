# Architecture

This document describes the system as it exists in the repository today —
not an aspirational design. Where the deployed infrastructure exceeds what
the application code actually does (e.g. PostgreSQL), that's called out
explicitly under [Known Gaps](#known-gaps).

## Components

### Backend (`backend/main.py`)

A single-file FastAPI application.

- **Framework:** FastAPI + Uvicorn, run directly via `python main.py`
  (`uvicorn.run(app, host="0.0.0.0", port=8000)`), not through a process
  manager.
- **CORS:** wide open (`allow_origins=["*"]`, all methods, all headers) —
  fine for a same-origin deployment behind the nginx proxy, but worth
  tightening if the API is ever exposed directly to the public internet.
- **Compression:** delegates to the system `gs` (Ghostscript) binary via
  `subprocess.run`:
  ```
  gs -sDEVICE=pdfwrite -dCompatibilityLevel=1.4 -dPDFSETTINGS=/ebook
     -dNOPAUSE -dQUIET -dBATCH -sOutputFile=<output> <input>
  ```
  `/ebook` is Ghostscript's medium-compression preset (screen-readable,
  smaller fonts/images than `/printer` or `/prepress`). The subprocess has
  a 120-second timeout and any exception or non-zero exit is treated as a
  generic compression failure.
- **Storage:** flat filesystem layout under `STORAGE_PATH` (default
  `/data/pdfs`), with `uploads/` and `compressed/` subdirectories created
  on startup. Files are named by a generated UUID (`file_id`), with no
  expiry or cleanup job — uploaded and compressed files accumulate
  indefinitely.
- **Routes:** every route is implemented once and re-exposed under `/api/*`
  by a thin wrapper function (e.g. `upload_api` calls `upload`). This lets
  the same backend serve requests proxied through nginx (`/api/...`) and
  direct requests during local development (bare paths).
- **No database access in code:** despite `psycopg2-binary` being a
  dependency and a full Postgres deployment existing in `k8s/`, `main.py`
  never imports `psycopg2` or opens a database connection. All state today
  is files on disk.

### Frontend (`frontend/`)

- **No build step.** `index.html` is a static file with inline `<script>`
  and Tailwind pulled from the CDN (`cdn.tailwindcss.com`) — there is no
  React/Vite/bundler pipeline in this repository, despite `AGENTS.md`
  describing one. Document the code as it is; treat any framework
  migration as future work (see [Roadmap](ROADMAP.md)).
- **Behavior:** a single drop-zone/file-picker posts to `API_URL = "/api"`,
  shows a progress state, then renders original/compressed size and a
  download link, or an error panel.
- **Serving:** nginx (alpine image) serves `index.html` as static content
  and reverse-proxies `/api/` to `http://backend:8000/` (`frontend/nginx.conf`),
  stripping the `/api` prefix via the trailing slash on `proxy_pass`.
  `client_max_body_size 50M` matches the "Max 50MB" hint shown in the UI.
  Long timeouts (`proxy_read_timeout 300s`, etc.) accommodate slow
  Ghostscript runs on large files.

### Database (`k8s/02-database.yaml`)

A standard PostgreSQL 15 (alpine) Deployment + Service + PVC, provisioned
in Kubernetes with a `pg_isready` liveness probe and 5Gi of persistent
storage. **Nothing in the application currently talks to it** — see
[Known Gaps](#known-gaps).

### Kubernetes manifests (`k8s/`)

Applied in numeric order, each isolated to the `pdf-compressor` namespace:

| File | Provisions |
|---|---|
| `00-namespace.yaml` | The `pdf-compressor` Namespace |
| `01-storage.yaml` | Two PV/PVC pairs: `pdf-storage` (10Gi, `ReadWriteMany`, hostPath) shared by backend replicas; `postgres` (5Gi, `ReadWriteOnce`, hostPath) for the database |
| `02-database.yaml` | Postgres Deployment + Service (`postgres:5432`) |
| `03-backend.yaml` | `backend-config` ConfigMap, backend Deployment (2 replicas, rolling update, init container that waits for Postgres via `nc -z postgres 5432`, liveness/readiness on `/health`), backend Service (`backend:8000`) |
| `04-frontend.yaml` | frontend Deployment (2 replicas, rolling update, liveness on `/`), frontend Service (`LoadBalancer`, port 80) |

Design choices worth noting:

- **`hostPath` PVs** — explicitly the simplest option for a single-node
  cluster (k3s/kind/minikube). The PV definitions themselves say as much.
  This does **not** work across multiple nodes; a real multi-node cluster
  needs a networked storage class (NFS, Longhorn, cloud block/file
  storage) swapped in.
  Note also that `pdf-storage-pv` requests `ReadWriteMany` over a
  `hostPath` volume — most provisioners only honor that on a single node;
  treat the `ReadWriteMany` access mode as aspirational until a real
  shared-storage backend is in place.
- **`imagePullPolicy: Never`** on both backend and frontend — images are
  expected to be built directly onto the node's local image store (e.g.
  `docker build` on the same machine running k3s), not pulled from a
  registry. Swap to `Always`/`IfNotPresent` plus a registry reference for
  any real multi-node or CI/CD deployment.
- **Init container "wait-for-db"** — the backend Deployment blocks pod
  startup until `postgres:5432` is reachable, even though the backend
  doesn't use the database yet. This is a forward-looking dependency that
  currently just adds startup latency.
- **Rolling updates with `maxUnavailable: 0`** on both backend and
  frontend — guarantees zero-downtime deploys at the cost of needing
  capacity for one extra pod during a rollout.

## Request Flow: Upload → Compress → Download

1. Browser posts a `multipart/form-data` request with the PDF to
   `POST /api/upload`.
2. nginx (frontend container/pod) proxies the request to
   `http://backend:8000/upload`.
3. FastAPI validates the filename ends in `.pdf`, generates a UUID
   (`file_id`), and writes the raw upload to
   `STORAGE_PATH/uploads/{file_id}.pdf`.
4. The backend shells out to Ghostscript, writing the compressed result to
   `STORAGE_PATH/compressed/{file_id}.pdf`.
5. On success, the backend computes the size delta and percentage saved,
   and returns a JSON summary (including `file_id`) to the browser.
6. The frontend renders the result and links "Download" to
   `GET /api/download/{file_id}`.
7. That request is proxied to the backend, which streams the file from
   `STORAGE_PATH/compressed/{file_id}.pdf` back as a `FileResponse`.

No step in this flow touches PostgreSQL today.

## Known Gaps

These are real discrepancies between what's deployed/declared and what the
code does, found while documenting the repo. Recorded here so they aren't
mistaken for designed behavior:

1. **Postgres is fully provisioned but unused.** `psycopg2-binary` is a
   pinned dependency, a Postgres Deployment/Service/PVC exists, and the
   backend's init container waits on port 5432 — but `main.py` never opens
   a connection or stores any metadata. Either wire it up (e.g. persist
   upload history, file expiry, audit log) or remove it to simplify the
   deployment. See [Roadmap](ROADMAP.md).
2. **Hardcoded database password in version control.** `k8s/02-database.yaml`
   (`POSTGRES_PASSWORD: "pdfpassword123"`) and the `backend-config`
   ConfigMap in `k8s/03-backend.yaml` (`DB_PASS: "pdfpassword123"`) both
   contain a plaintext password committed to the repo. Treat this value as
   already public and rotate it before any real deployment; the
   recommended fix is a Kubernetes `Secret` (or external secret manager)
   referenced via `secretKeyRef` instead of a `ConfigMap`/inline env value.
3. **`AGENTS.md` describes a different stack than what's implemented.** It
   references a React + Vite frontend and pikepdf/pdf-lib for compression;
   the actual repository has a static HTML/Tailwind-CDN frontend and a
   Ghostscript subprocess call. Treat `AGENTS.md` as a project brief /
   north star, and this document plus the README as the source of truth
   for current behavior.
4. **No file cleanup/expiry.** Every upload and its compressed counterpart
   are kept forever on the PVC; there's no TTL, cron, or manual purge
   mechanism.
5. **No authentication or rate limiting** on `/upload` — anyone who can
   reach the Service can upload files and consume storage/CPU.
