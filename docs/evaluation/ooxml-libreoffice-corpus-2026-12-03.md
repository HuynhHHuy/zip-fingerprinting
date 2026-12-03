# Bổ sung mẫu LibreOffice cho bộ mẫu OOXML tự động (`PH8-OOXML-001b`, #47)

**Ngày thực hiện:** 03/12/2026
**Môi trường:** Windows 11 10.0.26300, Python 3.11.9, LibreOffice 26.8.3.1
(`861effc5289d539f15c4c18d1ba8579ffd78728b`). `soffice.exe` có chữ ký Authenticode hợp lệ của
The Document Foundation, SHA-256 `b5c4d2ae…`.
**Script:** `scripts/generate_ooxml_corpus.py`, có bản sửa trong cùng PR (mục 3).

## 1. Kết quả sinh mẫu

Lệnh chạy:

```
python scripts/generate_ooxml_corpus.py --data-dir <ngoài repo> \
  --tool libreoffice_writer --tool libreoffice_calc --count 5 --forbid <tên người dùng/máy> ...
```

Run `run-ae83de30`: **10 `generated`, 0 `skipped`, 0 `failed`**. Run này chạy một lần, không chạy
lại.

| Phần mềm | Loại | Mẫu | Kích thước | SHA-256 khác nhau | `docprops_clean` |
| --- | --- | --- | --- | --- | --- |
| LibreOffice Writer 26.8.3.1 | `.docx` | 5 | 7 427 B | 5/5 | 5/5 |
| LibreOffice Calc 26.8.3.1 | `.xlsx` | 5 | 7 193 B | 5/5 | 5/5 |

- Mỗi mẫu là một lần `soffice --headless --convert-to` từ nguồn trung tính `document.fodt` hoặc
  `workbook.fods`. Tiêu đề và một ô dữ liệu được đánh số theo mẫu, nên SHA-256 khác nhau.
- Mỗi lần chạy dùng một profile người dùng tạm riêng.
- `docProps/core.xml` chỉ chứa `Nhom10`. Catalogue sau khi gộp hợp lệ theo `ooxml-corpus/v1`.

Cộng với 20 mẫu ngày 01/12 (MS Word, MS Excel, python-docx, openpyxl), **cả 6 phần mềm tự động
đều có 5 mẫu**, tổng cộng 30 mẫu.

## 2. Quan sát khi chạy classifier (không chỉnh luật)

Để kiểm tra, tôi chạy `zip-fingerprint ooxml` trên commit `f659c5e` với 10 mẫu. **Cả 10 bị phân
loại sai thành `Google Docs/Sheets`** với điểm 1.0. Luật `LibreOffice` chỉ được 0.25.
`OOXMLTamperingDetector` gắn `app_xml_structure_mismatch` cho cả 10 mẫu, tức là **10 dương tính
giả**: `app.xml` khai báo đúng là LibreOffice.

| Đặc trưng | Giả thuyết luật LibreOffice | Quan sát trên LibreOffice 26.8.3.1 |
| --- | --- | --- |
| `has_data_descriptor` | `False` | `True` |
| `content_types_first` | `True` | `False` |
| `deflate_gp_flags` | `[2]` | `[0]` |
| `timestamps_identical` | — | `True` |

Đây là bằng chứng cho #50. Luật hiện tại suy từ giả thuyết H1–H6 và không khớp bản LibreOffice
này. Theo quy trình, việc chỉnh luật để ở #50, kèm tập kiểm tra riêng. PR này **không sửa luật**.

## 3. Sửa lỗi script

Lần chạy đầu bị crash vì `subprocess.TimeoutExpired` ở `soffice.exe --version`, nên không có mẫu
nào được ghi. Run rỗng đó đã bị xóa.

Trên Windows, `soffice.exe` là trình khởi chạy GUI: không ghi gì ra stdout, và lần đó tiến trình
`soffice.bin` còn treo lại. Bản sửa:
- Ưu tiên `soffice.com`, bản console nằm cùng thư mục với `soffice.exe`. Bản này chờ tiến trình xong
  và trả stdout.
- Khi `--version` hoặc `--convert-to` quá thời gian, mẫu được ghi là `failed` kèm lý do, thay vì làm
  crash cả run.

Có 3 test mới trong `tests/integration/test_generate_ooxml_corpus.py`.

## 4. Giới hạn

- Mới chạy trên Windows. Checklist của #47 nhắc tới VM Ubuntu, nhưng DoD (≥5 mẫu mỗi phần mềm) đã
  đạt mà không cần lần chạy đó.
- Kích thước mẫu giống nhau trong từng loại vì nội dung chỉ khác vài ký tự.

## 5. Bằng chứng

Prerelease
[`evidence-ph8-ooxml-libreoffice-2026-12-03`](https://github.com/HuynhHHuy/zip-fingerprinting/releases/tag/evidence-ph8-ooxml-libreoffice-2026-12-03)
chứa `ph8-ooxml-libreoffice-2026-12-03.zip`, với SHA-256 `187cb1b3…`. Trong đó có 10 mẫu,
`metadata.json` của run, `ooxml_metadata.json`, `REDACTIONS.json` và `SHA256SUMS.txt`.

Đường dẫn thư mục tạm trong metadata đã được thay bằng `C:\Users\<user>`. `REDACTIONS.json` ghi
hash trước và sau của từng file, cùng SHA-256 và độ dài của chuỗi bị thay (không ghi bản rõ). Các
mẫu OOXML giữ nguyên byte. Manifest nằm ở
[evidence/ooxml-libreoffice-corpus-2026-12-03.json](evidence/ooxml-libreoffice-corpus-2026-12-03.json).
