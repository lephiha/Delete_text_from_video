# Text Remover — Xóa text/watermark trong video (CPU-only)

## Chạy thử (dev)
```bash
pip install -r requirements.txt
python desktop.py
```
Yêu cầu máy đã cài **ffmpeg** (thêm vào PATH).

## Cách hoạt động
- **Chế độ "Vùng cố định"**: bạn khoanh 1 hoặc nhiều khung trên frame đầu video (logo, watermark ở vị trí cố định). Khung đó được áp dụng để inpaint cho toàn bộ video — nhanh, ổn định, không cần OCR.
- **Chế độ "Tự động phát hiện (OCR)"**: dùng PaddleOCR để tìm vị trí text mỗi N frame (mặc định 5 frame/lần, đỡ tốn CPU), rồi inpaint theo mask đó. Hợp cho hardsub/phụ đề chạy theo lời thoại. **Cần cài thêm** `paddleocr` + `paddlepaddle` (comment sẵn trong requirements.txt) — chưa cài thì chế độ này sẽ báo lỗi khi chọn.
- Engine inpaint: `cv2.inpaint` (Telea) — nhẹ, chạy được real-time-ish trên CPU. Chất lượng ổn với vùng nhỏ/trung bình (logo, phụ đề 1-2 dòng). Với vùng lớn/nền phức tạp, kết quả có thể hơi mờ — đây là giới hạn tự nhiên khi không có GPU để chạy model nặng như ProPainter/LaMa.
- Audio gốc được giữ nguyên (mux lại bằng ffmpeg, không re-encode).

## Đóng gói thành .exe (PyInstaller + Inno Setup — giống pattern các app khác)
```bash
pyinstaller --name TextRemover --windowed --onedir ^
  --add-data "frontend;frontend" ^
  --add-data "backend;backend" ^
  desktop.py
```
Sau đó dùng Inno Setup để tạo installer từ thư mục `dist/TextRemover`, tương tự app Auto Translate Video / Blind Watermark.

## Nâng cấp sau này (nếu cần chất lượng cao hơn)
- Nếu sau này có máy có GPU: thay `cv2.inpaint` trong `backend/processor.py` bằng **ProPainter** hoặc **LaMa** — chất lượng cao hơn nhiều, đặc biệt với vùng lớn/nền chuyển động phức tạp.
- Với mode OCR, có thể track box giữa các frame (thay vì giữ nguyên mask N frame) để giảm giật khi text di chuyển nhanh.

## Cấu trúc project
```
text_remover_app/
  backend/
    main.py        # FastAPI: upload, preview, process, download
    processor.py    # logic lõi: mask, inpaint, mux audio
  frontend/
    index.html       # UI: upload + vẽ khung + theo dõi tiến trình
  desktop.py          # entry point pywebview + uvicorn
  requirements.txt
```
