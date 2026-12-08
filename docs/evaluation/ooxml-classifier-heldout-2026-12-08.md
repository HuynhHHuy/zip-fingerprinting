# Đánh giá bộ luật phân loại OOXML trên tập kiểm tra giữ riêng (`PH8-OOXML-003`, #50)

**Ngày thực hiện:** 08/12/2026
**Môi trường:** Windows 11 10.0.26300, Python 3.11.9.
**Đăng ký trước:** [docs/research/ooxml-050-preregistration.md](../research/ooxml-050-preregistration.md)
(commit `31043af`).
**Code luật và evaluator:** commit `717602f`, không sửa sau khi bắt đầu sinh tập kiểm tra.

## 1. Kết quả

Evaluator `experiments/evaluate_ooxml.py` chạy **một lần** trên 40 mẫu. Mỗi mẫu được phân loại
bằng CLI `zip-fingerprint ooxml`.

| Chỉ số | Kết quả | Ngưỡng đăng ký |
| --- | --- | --- |
| Accuracy | **40/40 = 100 %** | ≥ 95 % (≥ 38/40) → **đạt** |
| Candidate coverage | 40/40 | — |
| Accuracy trên SHA-256 duy nhất | 40/40 (40 hash khác nhau) | — |
| `ambiguous` / `unknown` / `not_opc` | 0 / 0 / 0 | — |
| `tampering_suspected` (chỉ số phụ) | 5/40 | — |

**Accuracy theo nhãn và ma trận nhầm lẫn.** Mọi mẫu đều nằm trên đường chéo, nên ma trận chỉ ghi
số mẫu đúng của từng nhãn:

| Nhãn thật | Mẫu | Dự đoán đúng | Phần mềm |
| --- | --- | --- | --- |
| Microsoft Office | 10 | 10 | Word 5, Excel 5 |
| python-docx/openpyxl | 10 | 10 | python-docx 5, openpyxl 5 |
| LibreOffice | 10 | 10 | Writer 5, Calc 5 |
| WPS Office | 5 | 5 | Writer 2, Spreadsheets 3 |
| Google Docs/Sheets | 5 | 5 | Docs 2, Sheets 3 |

Ma trận đầy đủ (nhãn thật × 5 nhãn, `ambiguous`, `unknown`, `not_opc`) nằm trong
`heldout-eval.json` của bằng chứng.

**Chỉ số phụ.** 5 mẫu python-docx bị gắn `tampering_suspected` do `app_xml_structure_mismatch`.
`app.xml` trong template mặc định của python-docx ghi "Microsoft Macintosh Word", trong khi cấu trúc
ZIP là python-docx. Đây là dương tính giả đã biết từ tập phát triển (§8 của bản đăng ký). Theo §3.1,
detector không được sửa trong #50.

### 1.1 Biên điểm (phân tích sau đánh giá, không đổi luật)

Sau lần đánh giá, CLI được chạy lại trên cùng 40 mẫu để ghi nhãn đứng thứ hai. Kết quả nằm trong
`margins.json`. Mọi mẫu đều có điểm 1.0 ở nhãn đúng.

| Nhãn thật | Nhãn thứ hai (điểm) | Điều kiện duy nhất tách hai nhãn |
| --- | --- | --- |
| Microsoft Office | WPS Office (0.43) hoặc python-docx/openpyxl (0.33) | — (lệch 4 điều kiện) |
| LibreOffice | Google Docs/Sheets (0.875) | `has_docprops_part` |
| Google Docs/Sheets | LibreOffice (0.875) | `has_docprops_part` |
| python-docx (docx) | WPS Office (0.857) | `compression_methods` |
| openpyxl (xlsx) | LibreOffice (0.875) | `has_data_descriptor` |
| WPS Office | python-docx/openpyxl (0.833) | `compression_methods` |

Bộ luật tách MS Office khỏi các nhãn khác với biên lớn. Bốn nhãn còn lại phân biệt với nhau chỉ
nhờ một điều kiện mỗi cặp. Nếu một phiên bản khác của phần mềm đổi đúng điều kiện đó, nhãn sẽ đổi
hoặc thành `ambiguous`. Ví dụ: WPS lưu file chỉ có entry deflate, hoặc Google bắt đầu ghi
`docProps`. Riêng cặp openpyxl–LibreOffice không được nêu trong §7 của bản đăng ký. Biên đó chỉ
thấy được sau đánh giá.

## 2. Tập kiểm tra

| Phần mềm | Phiên bản | Mẫu | Cách sinh |
| --- | --- | --- | --- |
| Microsoft Word, Excel | 16.0 | 5 + 5 | `generate_ooxml_corpus.py --start-index 6`, run `run-f5736818` |
| LibreOffice Writer, Calc | 26.8.3.1 | 5 + 5 | như trên |
| python-docx | 1.2.0 | 5 | như trên |
| openpyxl | 3.1.5 | 5 | run `run-03156e19` (làm lại do lỗi vận hành, xem 2.1) |
| WPS Office Writer | 12.1.0.29681 | 2 (#04, #05) | thủ công như #48 |
| WPS Office Spreadsheets | 12.1.0.29681 | 3 (#03–#05) | thủ công như #48 |
| Google Docs | web, 08/12/2026 | 2 (#04, #05) | thủ công qua Chrome 158.0.8127.108, như #48 |
| Google Sheets | web, 08/12/2026 | 3 (#03–#05) | như trên |

Trước khi đánh giá, SHA-256 của hai catalogue và `SHA256SUMS.txt` đã được đăng trên
[#50](https://github.com/HuynhHHuy/zip-fingerprinting/issues/50#issuecomment-7505645770).
Evaluator ghi lại cùng hash catalogue trong báo cáo của nó.

### 2.1 Sai khác so với bản đăng ký

- **Làm lại openpyxl.** Run `run-f5736818` bỏ qua 5 mẫu openpyxl (`status = skipped`) vì môi trường
  Python chính chưa cài openpyxl. Theo quy tắc lỗi vận hành ở §5, 5 mẫu được sinh một lần nữa trong
  run `run-03156e19`, dùng một môi trường Python 3.11.9 khác có openpyxl 3.1.5. Không có mẫu nào bị
  làm lại vì kết quả phân loại. 5 bản ghi `skipped` vẫn nằm trong catalogue và trong mục `excluded`
  của báo cáo evaluator.
- **"Cùng máy".** §5 ghi tập kiểm tra được sinh trên cùng máy với tập phát triển. Điều đó chỉ đúng
  với LibreOffice, WPS và Google. Metadata của các run tự động của tập phát triển (MS Office,
  python-docx, openpyxl; prerelease 01/12) ghi Windows 10.0.26200 và đường dẫn ổ `D:`, nên nhiều khả năng được
  sinh trên một máy khác. Tập kiểm tra chạy trên 10.0.26300. Phiên bản phần mềm vẫn giống nhau
  (Office 16.0, python-docx 1.2.0, openpyxl 3.1.5).
- **`git_dirty: true`** trong báo cáo evaluator chỉ do ba file chưa track của nhóm, không liên quan
  đến code. Không có thay đổi nào chưa commit trong file được track.
- **WPS Spreadsheets.** Bản này không có tùy chọn "Remove personal information…". Quy trình giữ như
  #48: tên người dùng WPS là `Nhom10`, file đầu vào và đầu ra nằm trong một thư mục trung tính.
- Khi tải mẫu Google, Chrome vẫn hiện hộp thoại *Save As* dù đã tắt tùy chọn hỏi vị trí lưu. Người
  dùng bấm *Save*, không đổi tên hay nội dung.

## 3. Quyền riêng tư

- Cả 10 mẫu thủ công được import bằng `import_ooxml_manual.py` với `--forbid`, và đều qua
  `check_ooxml_docprops`. Các mẫu WPS ghi `KSOProductBuildVer = 1033-12.1.0.29681`.
  `x15ac:absPath` của WPS Spreadsheets là thư mục trung tính `C:\nhom10-48\input\`.
- Metadata JSON của hai run tự động chứa đường dẫn trong thư mục người dùng Windows. Đường dẫn đã
  được thay bằng `C:\Users\<user>` **trước** khi tính hash đăng trên #50. `REDACTIONS.json` ghi hash
  trước và sau của 3 file bị thay, cùng SHA-256 và độ dài của chuỗi gốc (không ghi bản rõ). Mẫu
  OOXML giữ nguyên byte.
- Mẫu WPS Writer có `KSOTemplateDocerSaveRecord` như ở #48. Mẫu được công bố nguyên byte theo quyết
  định đã có.

## 4. Giới hạn

- Tập kiểm tra dùng cùng phiên bản phần mềm và cùng nguồn nội dung với tập phát triển. Kết quả đo độ
  ổn định của luật trên các lần tạo mới. Nó **không** đo khả năng tổng quát sang phiên bản khác
  (LibreOffice 7.x, Office cho Mac, WPS trên Linux, các bản Google sau này).
- Bốn nhãn không phải MS Office chỉ cách nhau một điều kiện (mục 1.1).
- `version_made_by` gồm cả byte hệ điều hành của máy tạo file. Mọi mẫu đều được tạo trên Windows,
  nên giá trị là 20. `zipfile` của Python trên Linux hay macOS ghi `create_system = 3`, tức
  `version_made_by = 0x0314`. Vì vậy mẫu python-docx/openpyxl tạo trên các hệ đó sẽ lệch điều kiện
  `version_made_by_values = (20,)`. CI trên Ubuntu cho thấy điều này qua các fixture test, sau đó
  fixture được cố định `create_system = 0`. Chưa có mẫu thật nào được tạo ngoài Windows.
- Mỗi nhãn WPS và Google chỉ có 5 mẫu. Với 40/40 mẫu đúng, khoảng tin cậy 95 % (Clopper–Pearson) của
  accuracy là khoảng 91,2–100 %.
- Mẫu Google đi qua bước chuyển đổi ODF → Google → OOXML. Chưa có mẫu soạn trực tiếp trên Google.
- Detector tampering vẫn báo nhầm trên mẫu python-docx gốc. Cần xử lý trong một issue riêng.

## 5. Kết luận

Theo điểm dừng §6.1: bộ luật **đạt** ngưỡng đã đăng ký, với accuracy 40/40 trên tập kiểm tra giữ
riêng. Đề nghị đóng #50 sau khi PR này được merge. Mọi thay đổi luật sau này cần một tập kiểm tra
mới và một bản đăng ký trước mới.

## 6. Bằng chứng

Prerelease
[`evidence-ph8-ooxml-heldout-2026-12-08`](https://github.com/HuynhHHuy/zip-fingerprinting/releases/tag/evidence-ph8-ooxml-heldout-2026-12-08)
chứa:
- `ph8-ooxml-heldout-2026-12-08.zip`: 40 mẫu, 5 bản ghi `skipped`, hai catalogue, metadata run, 10
  file đầu vào của mẫu thủ công, `REDACTIONS.json` và `SHA256SUMS.txt`;
- `heldout-eval.json`: báo cáo của evaluator;
- `margins.json`: phân tích sau đánh giá ở mục 1.1.

Manifest nằm ở
[evidence/ooxml-classifier-heldout-2026-12-08.json](evidence/ooxml-classifier-heldout-2026-12-08.json).
