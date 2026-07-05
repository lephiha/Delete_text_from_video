"""
Entry point desktop app: chạy FastAPI backend (uvicorn) trong thread nền,
mở cửa sổ pywebview trỏ tới frontend/index.html.
Đóng gói bằng PyInstaller + Inno Setup giống các app khác.
"""
import os
import sys
import threading
import time
import socket
import urllib.request

import uvicorn
import webview

BASE_DIR = os.path.dirname(os.path.abspath(sys.executable if getattr(sys, "frozen", False) else __file__))
BACKEND_DIR = os.path.join(BASE_DIR, "backend")
FRONTEND_INDEX = os.path.join(BASE_DIR, "frontend", "index.html")

sys.path.insert(0, BACKEND_DIR)

PORT = 8811


def wait_for_port(host, port, timeout=15):
    start = time.time()
    while time.time() - start < timeout:
        try:
            with socket.create_connection((host, port), timeout=0.5):
                return True
        except OSError:
            time.sleep(0.2)
    return False


def run_server():
    from main import app  # backend/main.py
    uvicorn.run(app, host="127.0.0.1", port=PORT, log_level="warning")


class Api:
    """Cầu nối JS <-> Python. Frontend gọi qua window.pywebview.api.<method>()."""

    def save_video(self, job_id: str):
        """Mở hộp thoại 'Lưu file' gốc của hệ điều hành, tải file từ backend
        và ghi ra đường dẫn user chọn. Cách này chắc ăn hơn dùng <a href> tải trực tiếp
        vì pywebview mặc định chặn tải file qua link."""
        window = webview.windows[0]
        save_path = window.create_file_dialog(
            webview.SAVE_DIALOG,
            save_filename="video_da_xoa_text.mp4",
            file_types=("Video MP4 (*.mp4)",),
        )
        if not save_path:
            return {"ok": False, "message": "Đã hủy"}

        if isinstance(save_path, (tuple, list)):
            save_path = save_path[0]

        try:
            url = f"http://127.0.0.1:{PORT}/api/download/{job_id}"
            urllib.request.urlretrieve(url, save_path)
            return {"ok": True, "path": save_path}
        except Exception as e:
            return {"ok": False, "message": str(e)}


def main():
    t = threading.Thread(target=run_server, daemon=True)
    t.start()

    if not wait_for_port("127.0.0.1", PORT):
        print("Backend không khởi động được, thoát.")
        sys.exit(1)

    webview.settings["ALLOW_DOWNLOADS"] = True  # fallback nếu có link tải trực tiếp ở đâu đó

    webview.create_window(
        "Xóa Text Trong Video",
        FRONTEND_INDEX,
        width=1200,
        height=780,
        min_size=(900, 600),
        js_api=Api(),
    )
    webview.start()


if __name__ == "__main__":
    main()
