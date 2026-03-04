# AGENTS.md - GSD (Git Shit Done) Methodology
## Core Principles

### 1. NO HALLUCINATIONS
- Every code change must be verified
- File exists? Check before writing
- Test before claiming success
- Error handling is mandatory

### 2. VERIFY REALITY
Before: claim something works
After: run it, prove it works
Pattern: Build → Test → Verify → Deploy

### 3. FAIL FAST, FIX CLEAR
- If command fails: STOP, show error
- No "probably works" - KNOW it works
- Clear error messages, not silent failures

### 4. NO YAPPING
- Less talk, more terminal output
- Show results, not promises
- Working code > explained code

## Project: PDF Compressor

### Architecture
- Frontend: React + Tailwind (Stitch MCP style)
- Backend: Python FastAPI (PDF compression logic)
- Database: PostgreSQL (metadata storage)
- K8s: Production with PV/PVC for persistence
- Public: ngrok tunnel

### Rules
1. Each tier deploys independently
2. Health checks on every pod
3. PVC for file storage (shared between pods)
4. Auto-restart on failure
5. No "magic" - every step explicit

## Stack
- Frontend: React, built with Vite
- Backend: Python, FastAPI, pikepdf/pdf-lib for compression
- Database: PostgreSQL 15
- K8s: k3s with proper resource limits
- Storage: HostPath PV for simplicity (production would use cloud)

## Success Criteria
- [ ] Upload PDF via web UI
- [ ] Backend compresses PDF
- [ ] Metadata stored in DB
- [ ] Files persist in K8s
- [ ] Public URL via ngrok
- [ ] Auto-replica replacement works
