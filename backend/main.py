import os
import re
import uuid
import threading
from typing import List, Optional

from fastapi import FastAPI, UploadFile, File, HTTPException, Request
from fastapi.responses import FileResponse, StreamingResponse
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

from processor import Job, Box, TextOverlay, get_preview_frame_b64, get_video_info, process_video

APP_DATA = os.path.join(os.path.expanduser("~"), ".text_remover_app")
UPLOAD_DIR = os.path.join(APP_DATA, "uploads")
OUTPUT_DIR = os.path.join(APP_DATA, "outputs")
os.makedirs(UPLOAD_DIR, exist_ok=True)
os.makedirs(OUTPUT_DIR, exist_ok=True)

app = FastAPI(title="Text Remover")
app.add_middleware(
    CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"]
)

JOBS: dict[str, Job] = {}
VIDEO_PATHS: dict[str, str] = {}  # video_id -> path trên đĩa


class BoxIn(BaseModel):
    x: int
    y: int
    w: int
    h: int


class OverlayIn(BaseModel):
    x: int
    y: int
    w: int
    h: int
    text: str
    font_size: int = 28


class ProcessRequest(BaseModel):
    video_id: str
    mode: str  # "static" | "auto_ocr"
    boxes: List[BoxIn] = []
    overlays: List[OverlayIn] = []


@app.post("/api/upload")
async def upload_video(file: UploadFile = File(...)):
    video_id = uuid.uuid4().hex
    ext = os.path.splitext(file.filename)[1] or ".mp4"
    save_path = os.path.join(UPLOAD_DIR, f"{video_id}{ext}")
    with open(save_path, "wb") as f:
        f.write(await file.read())
    VIDEO_PATHS[video_id] = save_path

    try:
        info = get_video_info(save_path)
    except Exception as e:
        raise HTTPException(400, f"File video không hợp lệ: {e}")

    return {"video_id": video_id, "info": info}


@app.get("/api/video/{video_id}")
def stream_video(video_id: str, request: Request):
    """Stream file video gốc cho thẻ <video> ở frontend, hỗ trợ Range để tua/seek."""
    path = VIDEO_PATHS.get(video_id)
    if not path:
        raise HTTPException(404, "video_id không tồn tại")

    file_size = os.path.getsize(path)
    range_header = request.headers.get("range")

    if range_header:
        m = re.match(r"bytes=(\d+)-(\d*)", range_header)
        start = int(m.group(1))
        end = int(m.group(2)) if m.group(2) else file_size - 1
        end = min(end, file_size - 1)
        chunk_size = end - start + 1

        def iter_range():
            with open(path, "rb") as f:
                f.seek(start)
                remaining = chunk_size
                while remaining > 0:
                    data = f.read(min(1024 * 1024, remaining))
                    if not data:
                        break
                    remaining -= len(data)
                    yield data

        headers = {
            "Content-Range": f"bytes {start}-{end}/{file_size}",
            "Accept-Ranges": "bytes",
            "Content-Length": str(chunk_size),
        }
        return StreamingResponse(iter_range(), status_code=206, headers=headers, media_type="video/mp4")

    def iter_full():
        with open(path, "rb") as f:
            yield from iter(lambda: f.read(1024 * 1024), b"")

    headers = {"Content-Length": str(file_size), "Accept-Ranges": "bytes"}
    return StreamingResponse(iter_full(), headers=headers, media_type="video/mp4")


@app.get("/api/preview/{video_id}")
def preview(video_id: str, frame: int = 0):
    path = VIDEO_PATHS.get(video_id)
    if not path:
        raise HTTPException(404, "video_id không tồn tại")
    b64 = get_preview_frame_b64(path, frame)
    return {"image_b64": b64}


@app.post("/api/process")
def start_process(req: ProcessRequest):
    path = VIDEO_PATHS.get(req.video_id)
    if not path:
        raise HTTPException(404, "video_id không tồn tại")
    if req.mode == "static" and not req.boxes:
        raise HTTPException(400, "Cần ít nhất 1 vùng (box) cho chế độ tĩnh")

    job_id = uuid.uuid4().hex
    output_path = os.path.join(OUTPUT_DIR, f"{job_id}.mp4")
    boxes = [Box(b.x, b.y, b.w, b.h) for b in req.boxes]
    overlays = [
        TextOverlay(box=Box(o.x, o.y, o.w, o.h), text=o.text, font_size=o.font_size)
        for o in req.overlays if o.text.strip()
    ]
    job = Job(job_id=job_id, video_path=path, output_path=output_path,
              mode=req.mode, static_boxes=boxes, overlays=overlays)
    JOBS[job_id] = job

    def run():
        job.status = "running"
        try:
            def cb(p):
                job.progress = p
            process_video(job, progress_cb=cb)
            job.status = "done"
            job.progress = 1.0
        except Exception as e:
            job.status = "error"
            job.error = str(e)

    threading.Thread(target=run, daemon=True).start()
    return {"job_id": job_id}


@app.get("/api/status/{job_id}")
def status(job_id: str):
    job = JOBS.get(job_id)
    if not job:
        raise HTTPException(404, "job_id không tồn tại")
    return {"status": job.status, "progress": job.progress, "error": job.error}


@app.get("/api/download/{job_id}")
def download(job_id: str):
    job = JOBS.get(job_id)
    if not job or job.status != "done":
        raise HTTPException(404, "Job chưa xong hoặc không tồn tại")
    return FileResponse(job.output_path, filename="video_da_xoa_text.mp4")


@app.get("/api/health")
def health():
    return {"ok": True}
