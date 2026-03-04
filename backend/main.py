#!/usr/bin/env python3
"""PDF Compression API - Fixed for /api route"""

from fastapi import FastAPI, File, UploadFile, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
import os
import uuid
import subprocess

app = FastAPI(title="PDF Compressor API")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

STORAGE_PATH = "/data/pdfs"

def compress_pdf(input_path: str, output_path: str) -> bool:
    try:
        cmd = [
            "gs", "-sDEVICE=pdfwrite", "-dCompatibilityLevel=1.4",
            "-dPDFSETTINGS=/ebook", "-dNOPAUSE", "-dQUIET", "-dBATCH",
            f"-sOutputFile={output_path}", input_path
        ]
        result = subprocess.run(cmd, capture_output=True, timeout=120)
        return result.returncode == 0 and os.path.exists(output_path)
    except:
        return False

@app.on_event("startup")
async def startup():
    os.makedirs(f"{STORAGE_PATH}/uploads", exist_ok=True)
    os.makedirs(f"{STORAGE_PATH}/compressed", exist_ok=True)

@app.get("/health")
def health():
    return {"status": "ok"}

@app.get("/api/health")
def health_api():
    return {"status": "ok"}

@app.post("/upload")
async def upload(file: UploadFile = File(...)):
    if not file.filename.endswith('.pdf'):
        raise HTTPException(400, "Only PDF files")
    
    file_id = str(uuid.uuid4())
    input_path = f"{STORAGE_PATH}/uploads/{file_id}.pdf"
    output_path = f"{STORAGE_PATH}/compressed/{file_id}.pdf"
    
    with open(input_path, "wb") as f:
        f.write(await file.read())
    
    orig_size = os.path.getsize(input_path)
    
    if compress_pdf(input_path, output_path):
        new_size = os.path.getsize(output_path)
        saved = round((1 - new_size/orig_size) * 100, 2)
        return {
            "file_id": file_id,
            "original_size": orig_size,
            "compressed_size": new_size,
            "compression_percent": saved,
            "status": "completed"
        }
    else:
        raise HTTPException(500, "Compression failed")

@app.post("/api/upload")
async def upload_api(file: UploadFile = File(...)):
    return await upload(file)

@app.get("/download/{file_id}")
def download(file_id: str):
    path = f"{STORAGE_PATH}/compressed/{file_id}.pdf"
    if os.path.exists(path):
        return FileResponse(path, filename=f"compressed.pdf")
    raise HTTPException(404, "Not found")

@app.get("/api/download/{file_id}")
def download_api(file_id: str):
    return download(file_id)

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)
