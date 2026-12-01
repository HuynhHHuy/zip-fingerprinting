# Checklist Tạo Mẫu OOXML Thủ Công — Google Docs/Sheets & WPS Office (`PH8-OOXML-001c`, #48)

**Phụ thuộc:** [`docs/research/ooxml-corpus-protocol.md`](ooxml-corpus-protocol.md) (`ooxml-corpus/v1`).  
**Mục tiêu DoD:** Tối thiểu **5 mẫu** từ Google Docs/Sheets và **5 mẫu** từ WPS Office (SHA-256 khác nhau), đầy đủ metadata thủ công, ảnh chụp phiên bản và vượt kiểm tra làm sạch `docProps`.

---

## 1. Chuẩn bị chung trước khi tạo mẫu

1. Mở bộ nguồn chuẩn trong `data/ooxml_corpus/sources/`:
   - Văn bản `.docx`: `document.txt`, `document.fodt` và ảnh `scripts/fixtures/corpus.jpg`.
   - Bảng tính `.xlsx`: `sheet_summary.csv`, `sheet_detail.csv`, `workbook.fods`.
2. **Đặt tác giả trung tính `Nhom10` trước khi tạo/lưu file:**
   - **WPS Office:** Settings → User Info → Name = `Nhom10`, xóa thông tin cá nhân khác nếu có.
   - **Google Docs / Sheets:** dùng tài khoản nghiên cứu trung tính (hoặc kiểm tra kỹ `docProps/core.xml` sau khi tải về; nếu tài khoản Google xuất hiện trong file thì không được đưa vào tập công bố).
3. Ghi lại danh sách từ khóa cá nhân cần cấm (`<ten-tai-khoan>`, `<email>`, `<ten-may>`) để truyền vào `--forbid` khi import.

---

## 2. Quy trình cho Google Docs & Google Sheets (tối thiểu 5 mẫu)

Lặp lại cho 5 mẫu (ví dụ 3 `.docx` từ Google Docs và 2 `.xlsx` từ Google Sheets), mỗi mẫu thêm ghi chú thứ tự `#01`…`#05` để có SHA-256 khác nhau:

- [ ] **Bước 1:** Tạo tài liệu mới trên Google Docs (hoặc Google Sheets).
- [ ] **Bước 2:** Nhập đúng nội dung từ `document.txt` + chèn ảnh `scripts/fixtures/corpus.jpg` (đối với Docs), hoặc nhập 2 sheet `TongHop` và `ChiTiet` kèm công thức `=SUM(B2:B4)`, `=AVERAGE(B2:B4)`, `=ChiTiet!C5` (đối với Sheets).
- [ ] **Bước 3:** Chụp màn hình giao diện/thông tin phiên bản (ví dụ Help / About hoặc ngày giờ trình duyệt) lưu thành ảnh PNG.
- [ ] **Bước 4:** Chọn **File → Download → Microsoft Word (.docx)** (hoặc **Microsoft Excel (.xlsx)**).
- [ ] **Bước 5:** Chạy lệnh import và kiểm sạch `docProps` ngay sau khi tải về:

```powershell
python scripts/import_ooxml_manual.py `
  --software "Google Docs" `
  --version "web-2026-12" `
  --os-name "Cloud" `
  --os-version "Google Workspace" `
  --doc-type docx `
  --archive "C:\Temp\gdocs_01.docx" `
  --screenshot "C:\Temp\gdocs_version.png" `
  --forbid "<ten-tai-khoan-google>" `
  --forbid "<email-google>" `
  --step "Tao tai lieu moi tren Google Docs" `
  --step "Nhap noi dung chuan document.txt va chen corpus.jpg" `
  --step "Tai ve dang Microsoft Word (.docx)"
```

---

## 3. Quy trình cho WPS Office (tối thiểu 5 mẫu)

Lặp lại cho 5 mẫu (ví dụ 3 `.docx` từ WPS Writer và 2 `.xlsx` từ WPS Spreadsheets):

- [ ] **Bước 1:** Mở WPS Office, vào **Settings → User Info** xác nhận tên người dùng là `Nhom10`.
- [ ] **Bước 2:** Mở `Help → About WPS Office`, chụp màn hình phiên bản đầy đủ (ví dụ `12.2.0.xxxx`).
- [ ] **Bước 3:** Mở nguồn chuẩn `document.fodt` (hoặc nhập từ `document.txt` + chèn `corpus.jpg`) / `workbook.fods` (2 sheet + công thức), thêm mã thứ tự `#01`…`#05`.
- [ ] **Bước 4:** Lưu thành `.docx` (WPS Writer) hoặc `.xlsx` (WPS Spreadsheets).
- [ ] **Bước 5:** Chạy lệnh import và kiểm sạch `docProps`:

```powershell
python scripts/import_ooxml_manual.py `
  --software "WPS Writer" `
  --version "<phien-ban-WPS>" `
  --os-name "Windows" `
  --os-version "<build-Windows>" `
  --doc-type docx `
  --archive "C:\Temp\wps_01.docx" `
  --screenshot "C:\Temp\wps_version.png" `
  --forbid "<ten-tai-khoan-wps>" `
  --forbid "<ten-user-windows>" `
  --step "Dat User Info = Nhom10 trong WPS Office" `
  --step "Mo nguon chuan va luu thanh .docx"
```

---

## 4. Kiểm tra và công bố

1. Kiểm tra lại toàn bộ `data/ooxml_metadata.json`:
   ```powershell
   python scripts/ooxml_corpus_schema.py validate data/ooxml_metadata.json --root .
   ```
2. **Không commit** các tệp `.docx`, `.xlsx` hay ảnh chụp màn hình vào Git. Đóng gói bundle kèm `SHA256SUMS.txt` và đăng lên GitHub **prerelease**.
