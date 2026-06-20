# Roadmap

A prioritized list of work that isn't done yet, derived from the gaps found
while documenting the current codebase (see
[ARCHITECTURE.md#known-gaps](ARCHITECTURE.md#known-gaps) and
[SPRINT-LOG.md](SPRINT-LOG.md)). Nothing here is scheduled — it's a backlog,
ordered roughly by impact and risk.

## Security (do first)

- [ ] Move the PostgreSQL password out of `k8s/02-database.yaml` and
      `k8s/03-backend.yaml` and into a Kubernetes `Secret`; rotate the
      currently-committed value (`pdfpassword123`), since it must be
      treated as already exposed.
- [ ] Add request size limits and basic abuse protection (rate limiting,
      optionally auth) in front of `/upload` — there is currently none
      beyond nginx's `client_max_body_size`.
- [ ] Validate uploaded file content (not just the `.pdf` filename suffix)
      before handing it to Ghostscript.
- [ ] Scope CORS down from `allow_origins=["*"]` once the deployment
      domain(s) are known.

## Reliability / Data

- [ ] Either connect the backend to PostgreSQL (persist upload metadata:
      file_id, sizes, timestamp, status) or remove the Postgres deployment
      to stop paying for infrastructure nothing uses.
- [ ] Add a retention/cleanup mechanism for files under `STORAGE_PATH` —
      today uploads and compressed files accumulate forever.
- [ ] Replace `hostPath` PersistentVolumes with a real networked storage
      class for any cluster with more than one node.
- [ ] Add automated tests: unit tests for the compression helper, and an
      integration test that exercises `/upload` → `/download` end to end.

## Features

- [ ] Compression quality selector (expose Ghostscript's other
      `PDFSETTINGS` presets — `/screen`, `/printer`, `/prepress` —
      instead of hardcoding `/ebook`).
- [ ] Multi-file / batch upload support.
- [ ] Upload history view, backed by the (eventually wired-up) Postgres
      metadata.
- [ ] Progress reporting for large files during the Ghostscript pass
      (currently the UI shows an indeterminate "Uploading..." state for
      the whole request).

## Platform / Ops

- [ ] CI pipeline: build both Docker images and run tests on every push.
- [ ] Add an Ingress manifest as a `LoadBalancer` alternative for clusters
      without a cloud/LB integration.
- [ ] Decide the frontend's long-term direction: keep the static
      HTML/Tailwind-CDN page (simple, no build step) or build out the
      React/Vite frontend referenced in `AGENTS.md`. Update `AGENTS.md`
      to match whichever path is chosen.
- [ ] Push built images to a registry and switch `imagePullPolicy` away
      from `Never` once deployment isn't strictly local-node-only.
