import os
import uuid
import threading
from typing import List

from fastapi import FastAPI, UploadFile, File, HTTPException
from fastapi.responses import FileResponse, JSONResponse
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

from processor import Job, Box, get_preview_frame_b64, get_video_info, process_video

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


class ProcessRequest(BaseModel):
    video_id: str
    mode: str  # "static" | "auto_ocr"
    boxes: List[BoxIn] = []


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
    job = Job(job_id=job_id, video_path=path, output_path=output_path,
              mode=req.mode, static_boxes=boxes)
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
