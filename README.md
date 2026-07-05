# Text Remover — Xóa Text / Watermark Trong Video (CPU-only)

Ứng dụng desktop giúp xóa logo, watermark hoặc phụ đề khỏi video bằng OpenCV Inpainting, đồng thời hỗ trợ chèn text mới vào vị trí vừa xóa. Thiết kế để chạy hoàn toàn trên **CPU**, không yêu cầu GPU.

---

## Tính năng

- Xóa logo / watermark cố định.
- Xóa phụ đề (hard subtitle) bằng OCR.
- Chèn text mới (hỗ trợ tiếng Việt Unicode).
- Preview video trực tiếp, có thể Play / Pause / tua timeline.
- Giao diện desktop bằng PyWebView.
- Giữ nguyên audio gốc sau khi xử lý.

---

# Cài đặt

## 1. Cài Python

Khuyến nghị Python **3.11.x**

## 2. Cài FFmpeg

Yêu cầu máy đã cài **FFmpeg** và thêm vào **PATH**.

Kiểm tra:

```bash
ffmpeg -version
```

Nếu hiển thị thông tin phiên bản là đã cài thành công.

---

## 3. Cài thư viện

Windows:

```bash
py -m pip install -r requirements.txt
```

Linux/macOS:

```bash
python3 -m pip install -r requirements.txt
```

---

# Chạy ứng dụng

Windows

```bash
py desktop.py
```

Linux/macOS

```bash
python3 desktop.py
```

---

# Các chế độ xử lý

## 1. Vùng cố định (Static Region)

Người dùng tự khoanh một hoặc nhiều vùng trên frame đầu tiên.

Các vùng này sẽ được áp dụng cho toàn bộ video.

Thích hợp cho:

- Logo
- Watermark
- Text đứng yên

Ưu điểm

- Rất nhanh
- Không cần OCR
- Tiêu tốn ít CPU

---

## 2. Tự động phát hiện (OCR)

Sử dụng PaddleOCR để phát hiện text định kỳ (mặc định mỗi vài frame).

Thích hợp cho:

- Hard subtitle
- Text chạy theo lời thoại

Nếu chưa cài PaddleOCR, chế độ này sẽ không hoạt động.

Cài thêm:

```bash
py -m pip install paddleocr paddlepaddle==3.2.2
```

---

# Engine xử lý

## OCR

- PaddleOCR

## Inpainting

Sử dụng:

```python
cv2.inpaint(..., cv2.INPAINT_TELEA)
```

Ưu điểm

- Chạy được trên CPU
- Không yêu cầu GPU
- Tốc độ tốt với logo và phụ đề

Lưu ý

Với vùng xóa lớn hoặc nền chuyển động phức tạp, chất lượng sẽ giảm. Đây là giới hạn của OpenCV Inpainting.

---

# Chèn text mới

Sau khi xóa, ứng dụng có thể chèn text mới vào đúng vị trí.

Sử dụng Pillow (PIL) để:

- hỗ trợ Unicode
- hiển thị tiếng Việt có dấu
- chọn font tùy ý

---

# Audio

Video sau khi xử lý sẽ:

- giữ nguyên audio gốc
- ghép lại bằng FFmpeg
- không thay đổi nội dung âm thanh

---

# Preview

Ứng dụng sử dụng thẻ `<video>` thay vì ảnh tĩnh.

Hỗ trợ:

- Play
- Pause
- Seek
- Timeline
- Preview trong quá trình thao tác

Có thêm nút **Bật vẽ khung** để chuyển đổi giữa:

- chế độ xem video
- chế độ chỉnh sửa vùng

Tránh việc canvas che mất các nút điều khiển video.

---

# Đóng gói thành EXE

PyInstaller:

```bash
py -m PyInstaller ^
  --name TextRemover ^
  --windowed ^
  --onedir ^
  --add-data "frontend;frontend" ^
  --add-data "backend;backend" ^
  desktop.py
```

Sau khi build:

```
dist/
└── TextRemover/
```

Có thể dùng **Inno Setup** để tạo installer.

---

# Hạn chế hiện tại

- Chỉ tối ưu cho CPU.
- Không phù hợp với vùng xóa quá lớn.
- OCR sẽ chậm hơn đáng kể so với chế độ vùng cố định.
- Chất lượng phụ thuộc vào nền phía sau vùng bị xóa.

---

# Hướng phát triển

Nếu có GPU, có thể thay thế OpenCV Inpainting bằng:

- ProPainter
- LaMa
- STTN

để cải thiện chất lượng đối với:

- vùng lớn
- nền phức tạp
- camera chuyển động

Ngoài ra có thể bổ sung:

- Tracking box giữa các frame.
- Batch processing nhiều video.
- Export nhiều định dạng.
- Tùy chỉnh font, màu và hiệu ứng text.

---

# Cấu trúc project

```
text_remover_app/
│
├── backend/
│   ├── main.py          # FastAPI API
│   └── processor.py     # OCR, Inpaint, Render, FFmpeg
│
├── frontend/
│   └── index.html       # Giao diện
│
├── desktop.py           # PyWebView + Uvicorn
│
├── requirements.txt
│
└── README.md
```

---

# Công nghệ sử dụng

- Python 3.11
- FastAPI
- OpenCV
- PaddleOCR
- Pillow
- FFmpeg
- PyWebView
- HTML / CSS / JavaScript
- PyInstaller
- Inno Setup