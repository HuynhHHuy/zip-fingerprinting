# Mẫu OOXML thủ công: Google Docs/Sheets và WPS Office (`PH8-OOXML-001c`, #48)

**Ngày thực hiện:** 07–08/12/2026
**Môi trường:** Windows 11 10.0.26300, Python 3.11.9.
**Script:** `scripts/import_ooxml_manual.py`, không sửa gì. Dữ liệu được ghi vào một `--data-dir`
ngoài repo.

## 1. Kết quả

| Phần mềm | Phiên bản | Loại | Mẫu | SHA-256 khác nhau | `docprops_clean` |
| --- | --- | --- | --- | --- | --- |
| WPS Office Writer | 12.1.0.29681 | `.docx` | 3 | 3/3 | 3/3 |
| WPS Office Spreadsheets | 12.1.0.29681 | `.xlsx` | 2 | 2/2 | 2/2 |
| Google Docs | web, 08/12/2026 | `.docx` | 3 | 3/3 | 3/3 |
| Google Sheets | web, 08/12/2026 | `.xlsx` | 2 | 2/2 | 2/2 |

- **WPS và Google mỗi bên có 5 mẫu.** Cộng với 30 mẫu tự động (MS Word, MS Excel, python-docx, openpyxl, LibreOffice Writer/Calc), bộ mẫu có
  **40 mẫu trên 8 phần mềm**. DoD của #48 (≥ 5 mẫu mỗi bên, tổng ≥ 25) đã đạt.
- Mỗi mẫu được import bằng `import_ooxml_manual.py` với danh sách `--forbid` gồm tên tài khoản
  Windows, tên tài khoản Google, email và tên GitHub. Cả 10 mẫu đều qua `check_ooxml_docprops`.
  Catalogue `ooxml_metadata.json` hợp lệ theo `ooxml-corpus/v1`.
- Nội dung là bản đánh số của nguồn trung tính trong repo: tiêu đề `… OOXML #0N` và ô
  `Dòng dữ liệu 1 (mẫu 0N)`. LibreOffice xuất nguồn ra `.odt/.ods` cho Google và `.rtf/.xls` cho
  WPS. Các file đầu vào nằm trong bundle.

## 2. Quy trình

**WPS Office 12.1.0.29681** (`wps.exe` và `et.exe` có chữ ký Authenticode của WPS SOFTWARE PTE.
LTD.; SHA-256 trong manifest):
1. Mở `nguon_van_ban_0N.rtf` hoặc `nguon_bang_tinh_0N.xls`, rồi *Save As* `.docx` hoặc `.xlsx`.
2. Với Writer: bật *Options → Security → Remove personal information from file properties on
   save* trong từng tài liệu trước khi lưu.
3. Với Spreadsheets: không có tùy chọn tương tự. Để tên người dùng không lộ, tên người dùng WPS được
   đặt là `Nhom10`, file đầu vào và đầu ra nằm trong một thư mục trung tính.

Bằng chứng phiên bản là `wps_version.json`, gồm phiên bản sản phẩm, SHA-256 và người ký của hai
file thực thi. File này thay cho ảnh chụp màn hình vì bản WPS này không có mục Help/About.

**Google Docs/Sheets** (web, Chrome 158.0.8127.108):
1. Tải `.odt` hoặc `.ods` lên Google Drive.
2. *Xem trước → Mở bằng Google Tài liệu/Trang tính* để chuyển sang định dạng Google.
3. *Tệp → Tải xuống → Microsoft Word (.docx)* hoặc *Microsoft Excel (.xlsx)*.

### Các lần làm lại (đã loại, không đưa vào bộ mẫu)

| Lần | Lý do loại |
| --- | --- |
| WPS mở thẳng `.odt` | WPS gửi file ODF lên dịch vụ chuyển đổi đám mây. File kết quả có `app.xml` của LibreOffice Linux, nên không phải mẫu WPS. |
| `wps_writer_01` lần đầu | `dc:creator` là tên tài khoản Windows, vì WPS bỏ qua `\author` trong RTF. |
| `wps_sheet_01` lần đầu | `x15ac:absPath` trong `xl/workbook.xml` chứa đường dẫn thư mục người dùng. |

## 3. Quan sát khi chạy classifier (không chỉnh luật)

Lệnh `zip-fingerprint ooxml` chạy trên commit `f04332b`:

| Nhóm | Dự đoán | `tampering_suspected` |
| --- | --- | --- |
| Google Docs/Sheets (5) | `Google Docs/Sheets` 5/5, điểm 1.0 | 0/5 |
| WPS Office (5) | `python-docx/openpyxl` 5/5, điểm 1.0 | 5/5 (`app_xml_structure_mismatch`) |

| Đặc trưng | Google | WPS | LibreOffice 26.8 (#47) |
| --- | --- | --- | --- |
| `has_data_descriptor` | `True` | `False` | `True` |
| `content_types_first` | `False` | `True` | `False` |
| `deflate_gp_flags` | `[0]` | `[0]` | `[0]` |
| `timestamps_identical` | `True` | `True` | `True` |
| Thời điểm DOS của entry | giờ xuất file theo múi giờ Thái Bình Dương | cố định `2012-07-02 09:52:14` | — |
| `docProps/*` | không có | `app.xml`, `core.xml`, `custom.xml` (`KSOProductBuildVer`, `ICV`) | có |

Ghi chú cho #50:
- Classifier hiện không có luật WPS. Cấu trúc ZIP của WPS trùng với giả thuyết cho
  python-docx/openpyxl. Vì vậy cả 5 mẫu WPS bị phân loại sai và bị gắn cờ tampering, tức là
  **5 dương tính giả**.
- Có thể phân biệt WPS bằng timestamp cố định năm 2012, bằng `KSOProductBuildVer`/`ICV` trong
  `custom.xml`, và bằng `x15ac:absPath` (Spreadsheets).
- Google không ghi `docProps`. Ngược lại, các đặc trưng cấu trúc ZIP của Google trùng với
  LibreOffice 26.8. Đây là lý do 10 mẫu LibreOffice của #47 bị nhận nhầm thành Google.

## 4. Quyền riêng tư

- Trong `docProps` của mẫu WPS Writer có `KSOTemplateDocerSaveRecord`, base64 của
  `{"hdid": …}`. Đây nhiều khả năng là mã định danh thiết bị, giống nhau ở cả 3 mẫu Writer. Nhóm
  quyết định **công bố nguyên byte** vì đây là dấu vết provenance thật của WPS. Báo cáo này không
  ghi lại giá trị đó.
- GUID trong `Application` của WPS Writer (`WPS Office_12.1.0.29681_F1E327BC-…`) cũng xuất hiện
  trong các file WPS công khai khác ở phiên bản khác, nên là mã của sản phẩm, không gắn với máy.
- Không có file nào chứa tên tài khoản, email hay đường dẫn cục bộ. Kiểm tra gồm regex trên mọi
  entry của mẫu và file đầu vào, cộng với `--forbid` khi import. Bundle không chứa ảnh chụp màn
  hình.
- Mẫu Google được tạo bằng tài khoản Google cá nhân của một thành viên. Các file tạm trên Drive đã
  được dọn: bản trùng do chuyển đổi lặp đã chuyển vào thùng rác.

## 5. Giới hạn

- Mỗi bên chỉ có một phiên bản (WPS 12.1.0.29681 trên Windows; Google web vào một ngày) và chỉ một
  máy.
- Mẫu Google đi qua bước chuyển đổi ODF → Google → OOXML. Chưa có mẫu soạn trực tiếp trên Google
  Docs. Cấu trúc ZIP khi xuất có thể không phụ thuộc vào nguồn, nhưng chưa được kiểm.
- Mỗi lần thao tác chỉ được ghi nhận một lần, không lặp lại để đo độ ổn định.

## 6. Bằng chứng

Prerelease
[`evidence-ph8-ooxml-manual-2026-12-08`](https://github.com/HuynhHHuy/zip-fingerprinting/releases/tag/evidence-ph8-ooxml-manual-2026-12-08)
chứa `ph8-ooxml-manual-2026-12-08.zip`. Trong đó có 10 mẫu, `ooxml_metadata.json`, 10 file đầu
vào, `wps_version.json`, `REDACTIONS.json` (không có chuỗi nào bị thay) và `SHA256SUMS.txt`.
Manifest nằm ở
[evidence/ooxml-manual-corpus-2026-12-08.json](evidence/ooxml-manual-corpus-2026-12-08.json).
