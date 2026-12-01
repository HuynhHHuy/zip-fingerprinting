# Quy trình, Schema và Quy tắc Làm sạch Bộ mẫu OOXML (`PH8-OOXML-001a`, #46)

**Trạng thái:** Chuẩn hóa trước khi sinh mẫu (chặn `#47` `PH8-OOXML-001b`, `#48` `PH8-OOXML-001c`, và `#49` `PH8-OOXML-002`).  
**Tác giả trung tính mặc định:** `Nhom10`  
**Schema metadata:** `ooxml-corpus/v1` tại [data/ooxml_metadata.json](../../data/ooxml_metadata.json)

---

## 1. Mục tiêu và Phạm vi

Tài liệu này chốt quy trình thống nhất trước khi sinh bất kỳ tệp `.docx` hoặc `.xlsx` thực nghiệm nào cho Giai đoạn 8 (OOXML):

1. Mọi phần mềm tự động (`#47`: MS Word/Excel COM, LibreOffice, `python-docx`, `openpyxl`) và thủ công (`#48`: Google Docs/Sheets, WPS Office) phải nhập từ **cùng một nội dung chuẩn trung tính** để các khác biệt cấu trúc ZIP không đến từ khác biệt nội dung đầu vào.
2. Mọi mẫu phải được ghi nhận theo schema **`ooxml-corpus/v1`** với nhãn và căn cứ nhãn độc lập (lấy từ lệnh/thao tác thực tế, tuyệt đối không lấy từ output classifier).
3. Mọi tệp đầu ra phải qua kiểm tra làm sạch `docProps` trước khi đóng gói hoặc công bố prerelease, và **tuyệt đối không commit file `.docx`/`.xlsx` nhị phân vào Git**.

---

## 2. Nội dung Nguồn Trung tính (`data/ooxml_corpus/sources/`)

Toàn bộ nguồn chuẩn dùng mã hóa UTF-8 (chuẩn hóa NFC), tác giả `Nhom10`, không chứa tên người, email hay đường dẫn máy cá nhân:

| Loại tài liệu | Tệp nguồn | Nội dung & vai trò |
| --- | --- | --- |
| **Văn bản (`.docx`)** | `data/ooxml_corpus/sources/document.txt` | Đặc tả văn bản thuần: tiêu đề, đề mục, 2 đoạn văn tiếng Việt có dấu đầy đủ (`ă, â, đ, ê, ô, ơ, ư` và 5 dấu thanh), bảng 3×3 và tham chiếu ảnh `scripts/fixtures/corpus.jpg`. |
| **Văn bản (`.docx`)** | `data/ooxml_corpus/sources/document.fodt` | Flat ODF 1.2 Text XML chuẩn hóa chứa đúng tiêu đề, đoạn văn, bảng 3×3, `<meta:initial-creator>Nhom10</meta:initial-creator>`, `<dc:creator>Nhom10</dc:creator>` và bytes ảnh `corpus.jpg` (base64). Dùng trực tiếp cho LibreOffice (`soffice --headless --convert-to docx`) hoặc mở bằng MS Word/WPS. |
| **Bảng tính (`.xlsx`)** | `data/ooxml_corpus/sources/sheet_summary.csv` | Dữ liệu sheet 1 (`TongHop`): 3 dòng số liệu và 3 công thức (`=SUM(B2:B4)`, `=AVERAGE(B2:B4)`, `=ChiTiet!C5`). |
| **Bảng tính (`.xlsx`)** | `data/ooxml_corpus/sources/sheet_detail.csv` | Dữ liệu sheet 2 (`ChiTiet`): 4 dòng danh mục và giá trị số. |
| **Bảng tính (`.xlsx`)** | `data/ooxml_corpus/sources/workbook.fods` | Flat ODF 1.2 Spreadsheet XML chứa đủ 2 sheet (`TongHop`, `ChiTiet`), công thức ODF (`SUM`, `AVERAGE`, tham chiếu chéo `[ChiTiet.C5]`) và metadata tác giả `Nhom10`. |

### Hướng dẫn nạp cho từng nhóm phần mềm
- **LibreOffice (`soffice --headless --convert-to`):** chuyển trực tiếp từ `document.fodt` và `workbook.fods`.
- **MS Word / Excel (COM automation):** nạp nội dung từ `document.fodt` / `workbook.fods` (hoặc dựng lại đúng văn bản, bảng, công thức, ảnh `corpus.jpg` qua API) sau khi đặt UserName/Author = `Nhom10`.
- **`python-docx` / `openpyxl`:** đọc text/CSV và `scripts/fixtures/corpus.jpg` để dựng đúng cấu trúc bảng, công thức và thiết lập `core_properties.author = "Nhom10"`.
- **Google Docs/Sheets & WPS Office (thủ công, `#48`):** nhập/mở từ nguồn chuẩn trên, đặt tác giả trung tính trước khi tải về/lưu thành `.docx` và `.xlsx`.

---

## 3. Schema Metadata `ooxml-corpus/v1`

Tệp `data/ooxml_metadata.json` sử dụng cấu trúc JSON sau (kiểm tra bằng `scripts/ooxml_corpus_schema.py validate`):

- **Cấp gốc:**
  - `schema`: bắt buộc bằng `"ooxml-corpus/v1"`.
  - `neutral_author`: chuỗi khác rỗng (mặc định `"Nhom10"`).
  - `sources`: danh sách khác rỗng các tệp nguồn chuẩn (`path` POSIX tương đối, `size` > 0, `sha256` 64 ký tự hex thường).
  - `bundles`: đối tượng map tên bundle prerelease với thông tin tải về và checksum manifest.
  - `runs`: danh sách các lần chạy thu thập mẫu.
  - `samples`: danh sách từng mẫu hoặc ô bị `skipped` / `failed`.

- **Mỗi phần tử trong `samples`:**
  - `id`: định danh duy nhất (chuỗi khác rỗng).
  - `software`: `{ "name": "<tên phần mềm>", "version": "<phiên bản thực tế>" }`.
  - `os`: `{ "name": "<hệ điều hành>", "version": "<phiên bản/build>" }`.
  - `document_type`: `"docx"` hoặc `"xlsx"`.
  - `creation_mode`: `"automated"` hoặc `"manual"`:
    - Nếu `"automated"`: bắt buộc có `argv` (mảng chuỗi câu lệnh đã chạy).
    - Nếu `"manual"`: bắt buộc có `steps` (mảng chuỗi các bước thao tác đã làm) và `recorded_at` (timestamp ISO-8601).
  - `label`: nhãn phần mềm tạo mẫu (ground truth từ công cụ thực tế đã chạy).
  - `label_basis`: căn cứ xác định nhãn (ví dụ: lệnh CLI/COM đã gọi hoặc nhật ký thao tác thủ công + ảnh chụp phiên bản).
  - `status`: `"generated"`, `"skipped"`, hoặc `"failed"`:
    - Nếu `"generated"`: bắt buộc có `path` (đường dẫn POSIX tương đối an toàn), `sha256`, `size`, và `docprops_clean: true`.
    - Nếu `"skipped"` hoặc `"failed"`: bắt buộc có `reason` giải thích rõ lý do.

---

## 4. Quy tắc Làm sạch & Phân phối Dữ liệu

1. **Thiết lập tác giả trung tính trước khi tạo file:**
   - Đặt tên tác giả/người dùng là **`Nhom10`** trước khi tạo hoặc xuất tài liệu:
     - MS Word/Excel: `Application.UserName = "Nhom10"` (hoặc File → Options → General → User name).
     - LibreOffice: Tools → Options → LibreOffice → User Data (hoặc giữ metadata `Nhom10` từ `.fodt`/`.fods`).
     - WPS Office: Settings → User Info → Name = `Nhom10`.
     - `python-docx` / `openpyxl`: gán `core_properties.author = "Nhom10"`, `last_modified_by = "Nhom10"`.
     - Google Docs/Sheets: kiểm tra lại `docProps/core.xml` sau khi export (nếu tài khoản Google bị ghi vào `<dc:creator>` hoặc `<cp:lastModifiedBy>`, ghi nhận vào quy trình làm sạch hoặc dùng tài khoản nghiên cứu trung tính; tuyệt đối không lộ tên thật/email cá nhân).

2. **Kiểm tra `docProps` tự động trước khi nhận mẫu:**
   - Kiểm tra trực tiếp trong bộ nhớ (không giải nén ra đĩa) 3 tệp `docProps/core.xml`, `docProps/app.xml`, `docProps/custom.xml`:
     ```powershell
     python scripts/ooxml_corpus_schema.py check-docprops <duong-dan-file.docx> --forbid <ten-tai-khoan> --forbid <ten-may>
     ```
   - Trình kiểm tra từ chối:
     - Giá trị `<dc:creator>`, `<cp:lastModifiedBy>`, `<Manager>`, `<Company>` khác danh sách cho phép (`Nhom10`).
     - Bất kỳ địa chỉ email, đường dẫn cá nhân (`C:\Users\...`, `/Users/...`, `/home/...`, UNC `\\host\...`), hoặc từ khóa cấm nào trong text/thuộc tính XML.
     - XML vượt quá 1 MiB hoặc chứa `<!DOCTYPE` / `<!ENTITY`.

3. **Không commit file nhị phân lên Git:**
   - `.gitignore` bỏ qua `data/ooxml_corpus/run-*/` và các tệp `*.docx`, `*.xlsx`, `*.pptx` trong `data/ooxml_corpus/`.
   - Chỉ commit nguồn trung tính (`data/ooxml_corpus/sources/`), catalogue `data/ooxml_metadata.json`, và mã kiểm thử.
   - Các tệp `.docx`/`.xlsx` thật được đóng gói kèm `SHA256SUMS.txt` và phát hành qua GitHub **prerelease**.

---

## 5. Kiểm tra Hợp lệ Nhanh

```powershell
python scripts/ooxml_corpus_schema.py validate data/ooxml_metadata.json --root .
python -m pytest tests/unit/test_ooxml_corpus_schema.py
```
