"""
Core xử lý: đọc video, tạo mask (tĩnh hoặc auto-detect bằng OCR),
inpaint từng frame, ghép lại video + mux audio gốc bằng ffmpeg.

Engine mặc định: cv2.inpaint (Telea) - chạy tốt trên CPU, tốc độ nhanh.
Có thể nâng cấp sau bằng LaMa nếu cần chất lượng cao hơn (chậm hơn nhiều trên CPU).
"""
import os
import cv2
import numpy as np
import base64
import subprocess
import tempfile
import shutil
from dataclasses import dataclass, field
from typing import List, Optional, Callable
from PIL import Image, ImageDraw, ImageFont

# ---------- Data structures ----------

@dataclass
class Box:
    x: int
    y: int
    w: int
    h: int

    def to_mask_rect(self, pad: int = 4):
        return (max(0, self.x - pad), max(0, self.y - pad),
                self.w + pad * 2, self.h + pad * 2)


@dataclass
class TextOverlay:
    """Text mới sẽ vẽ đè vào đúng vị trí vừa xóa (VD phụ đề dịch)."""
    box: Box
    text: str
    font_size: int = 28
    text_color: tuple = (255, 255, 255)   # RGB
    bg_color: Optional[tuple] = (0, 0, 0)  # RGB nền, None = không vẽ nền


@dataclass
class Job:
    job_id: str
    video_path: str
    output_path: str
    mode: str  # "static" | "auto_ocr"
    static_boxes: List[Box] = field(default_factory=list)
    overlays: List[TextOverlay] = field(default_factory=list)
    status: str = "pending"  # pending|running|done|error
    progress: float = 0.0
    error: Optional[str] = None


# ---------- Video helpers ----------

def get_video_info(video_path: str) -> dict:
    cap = cv2.VideoCapture(video_path)
    if not cap.isOpened():
        raise RuntimeError(f"Không mở được video: {video_path}")
    info = {
        "fps": cap.get(cv2.CAP_PROP_FPS) or 25.0,
        "frame_count": int(cap.get(cv2.CAP_PROP_FRAME_COUNT)),
        "width": int(cap.get(cv2.CAP_PROP_FRAME_WIDTH)),
        "height": int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT)),
    }
    cap.release()
    return info


def get_preview_frame_b64(video_path: str, frame_index: int = 0) -> str:
    """Lấy 1 frame làm ảnh preview để user khoanh vùng text trên UI."""
    cap = cv2.VideoCapture(video_path)
    cap.set(cv2.CAP_PROP_POS_FRAMES, frame_index)
    ok, frame = cap.read()
    cap.release()
    if not ok:
        raise RuntimeError("Không đọc được frame preview")
    ok, buf = cv2.imencode(".jpg", frame, [cv2.IMWRITE_JPEG_QUALITY, 90])
    return base64.b64encode(buf.tobytes()).decode("utf-8")


# ---------- Mask building ----------

def cv2_zeros(h, w):
    return np.zeros((h, w), dtype="uint8")


def build_static_mask(frame_shape, boxes: List[Box]):
    h, w = frame_shape[:2]
    mask = cv2_zeros(h, w)
    for b in boxes:
        rx, ry, rw, rh = b.to_mask_rect()
        rx2, ry2 = min(w, rx + rw), min(h, ry + rh)
        mask[ry:ry2, rx:rx2] = 255
    return mask


# ---------- Vẽ text mới (hỗ trợ tiếng Việt có dấu) ----------

_FONT_CANDIDATES = [
    "arial.ttf",           # Windows
    "seguisym.ttf",        # Windows fallback
    "DejaVuSans-Bold.ttf", # Linux
    "DejaVuSans.ttf",
]
_font_cache = {}


def _get_font(size: int):
    if size in _font_cache:
        return _font_cache[size]
    font = None
    for name in _FONT_CANDIDATES:
        try:
            font = ImageFont.truetype(name, size)
            break
        except Exception:
            continue
    if font is None:
        font = ImageFont.load_default()
    _font_cache[size] = font
    return font


def draw_text_overlay(frame, overlay: TextOverlay):
    """Vẽ text (có dấu tiếng Việt) đè lên đúng vùng box vừa inpaint.
    Dùng PIL vì cv2.putText không hỗ trợ Unicode/dấu tiếng Việt."""
    img_pil = Image.fromarray(cv2.cvtColor(frame, cv2.COLOR_BGR2RGB))
    draw = ImageDraw.Draw(img_pil)
    font = _get_font(overlay.font_size)
    b = overlay.box

    if overlay.bg_color is not None:
        draw.rectangle([b.x, b.y, b.x + b.w, b.y + b.h], fill=overlay.bg_color)

    # Căn giữa chữ theo chiều dọc trong box, xuống dòng nếu text dài hơn box
    lines = _wrap_text(draw, overlay.text, font, b.w)
    line_height = font.size + 4
    total_h = line_height * len(lines)
    start_y = b.y + max(0, (b.h - total_h) // 2)
    for i, line in enumerate(lines):
        tw = draw.textlength(line, font=font)
        tx = b.x + max(0, (b.w - tw) // 2)
        draw.text((tx, start_y + i * line_height), line, font=font, fill=overlay.text_color)

    return cv2.cvtColor(np.array(img_pil), cv2.COLOR_RGB2BGR)


def _wrap_text(draw, text, font, max_width):
    """Tự xuống dòng cho vừa chiều rộng box."""
    words = text.split()
    lines, cur = [], ""
    for word in words:
        trial = f"{cur} {word}".strip()
        if draw.textlength(trial, font=font) <= max_width or not cur:
            cur = trial
        else:
            lines.append(cur)
            cur = word
    if cur:
        lines.append(cur)
    return lines or [text]


_ocr_engine = None


def _get_ocr_engine():
    """Lazy-load model detect text (paddleocr >= 3.x).
    Dùng TextDetection thay vì PaddleOCR pipeline đầy đủ vì mình chỉ cần
    VỊ TRÍ text để tạo mask, không cần nhận diện nội dung chữ -> nhanh hơn nhiều."""
    global _ocr_engine
    if _ocr_engine is None:
        from paddleocr import TextDetection
        _ocr_engine = TextDetection()
    return _ocr_engine


def _extract_dt_polys(result_item):
    """paddleocr 3.x trả về object hỗ trợ truy cập kiểu dict, nhưng cấu trúc
    lồng nhau tùy phiên bản nhỏ. Thử vài cách truy cập để tương thích."""
    for getter in (
        lambda r: r["dt_polys"],
        lambda r: r["res"]["dt_polys"],
        lambda r: r.res["dt_polys"],
    ):
        try:
            return getter(result_item)
        except (KeyError, TypeError, AttributeError):
            continue
    return []


def detect_text_boxes(frame) -> List[Box]:
    """Detect text trên 1 frame, trả về list Box. Dùng cho mode auto_ocr."""
    engine = _get_ocr_engine()
    results = engine.predict(frame, batch_size=1)
    boxes = []
    for item in results:
        polys = _extract_dt_polys(item)
        for poly in polys:
            xs = [p[0] for p in poly]
            ys = [p[1] for p in poly]
            x, y = int(min(xs)), int(min(ys))
            w, h = int(max(xs) - x), int(max(ys) - y)
            boxes.append(Box(x, y, w, h))
    return boxes


# ---------- Inpaint ----------

def inpaint_frame(frame, mask, radius: int = 5):
    """cv2.inpaint - nhanh, chạy tốt trên CPU. Telea cho kết quả mượt hơn NS
    với vùng nhỏ/trung bình như logo, phụ đề."""
    return cv2.inpaint(frame, mask, radius, cv2.INPAINT_TELEA)


# ---------- Main pipeline ----------

def process_video(
    job: Job,
    ocr_sample_interval: int = 5,
    progress_cb: Optional[Callable[[float], None]] = None,
):
    """
    job.mode == "static": job.static_boxes áp dụng cho toàn bộ video.
    job.mode == "auto_ocr": detect text mỗi `ocr_sample_interval` frame,
        giữ nguyên mask đó cho các frame ở giữa (tránh chạy OCR mọi frame -> quá chậm trên CPU).
    """
    cap = cv2.VideoCapture(job.video_path)
    if not cap.isOpened():
        raise RuntimeError("Không mở được video đầu vào")

    fps = cap.get(cv2.CAP_PROP_FPS) or 25.0
    w = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
    h = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
    total = int(cap.get(cv2.CAP_PROP_FRAME_COUNT)) or 1

    tmp_dir = tempfile.mkdtemp(prefix="txtrm_")
    silent_video = os.path.join(tmp_dir, "silent.mp4")
    fourcc = cv2.VideoWriter_fourcc(*"mp4v")
    writer = cv2.VideoWriter(silent_video, fourcc, fps, (w, h))

    static_mask = None
    if job.mode == "static":
        static_mask = build_static_mask((h, w), job.static_boxes)

    cached_mask = None
    frame_idx = 0
    try:
        while True:
            ok, frame = cap.read()
            if not ok:
                break

            if job.mode == "static":
                mask = static_mask
            else:  # auto_ocr
                if frame_idx % ocr_sample_interval == 0 or cached_mask is None:
                    boxes = detect_text_boxes(frame)
                    cached_mask = build_static_mask((h, w), boxes) if boxes else cv2_zeros(h, w)
                mask = cached_mask

            if mask is not None and mask.any():
                out_frame = inpaint_frame(frame, mask)
            else:
                out_frame = frame

            for overlay in job.overlays:
                out_frame = draw_text_overlay(out_frame, overlay)

            writer.write(out_frame)
            frame_idx += 1
            if progress_cb and frame_idx % 10 == 0:
                progress_cb(min(0.95, frame_idx / total))
    finally:
        cap.release()
        writer.release()

    # Mux lại audio gốc bằng ffmpeg (copy audio, không re-encode)
    _mux_audio(job.video_path, silent_video, job.output_path)
    shutil.rmtree(tmp_dir, ignore_errors=True)
    if progress_cb:
        progress_cb(1.0)


def _mux_audio(original_video: str, silent_video: str, output_path: str):
    # Kiểm tra video gốc có audio stream không
    probe = subprocess.run(
        ["ffprobe", "-v", "error", "-select_streams", "a", "-show_entries",
         "stream=index", "-of", "csv=p=0", original_video],
        capture_output=True, text=True
    )
    has_audio = probe.stdout.strip() != ""

    if has_audio:
        cmd = [
            "ffmpeg", "-y", "-i", silent_video, "-i", original_video,
            "-c:v", "copy", "-c:a", "aac", "-map", "0:v:0", "-map", "1:a:0",
            "-shortest", output_path,
        ]
    else:
        cmd = ["ffmpeg", "-y", "-i", silent_video, "-c:v", "copy", output_path]

    result = subprocess.run(cmd, capture_output=True, text=True)
    if result.returncode != 0:
        raise RuntimeError(f"ffmpeg mux lỗi: {result.stderr[-800:]}")
