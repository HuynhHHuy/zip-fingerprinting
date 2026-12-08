# Đăng ký trước: luật phân loại OOXML và tập kiểm tra độc lập (#50, `PH8-OOXML-003`)

**Ngày đăng ký:** 08/12/2026.
**Trạng thái:** đăng ký trước. Tập kiểm tra (mục 5) chưa có mẫu nào, và code cho các luật ở
mục 3 chưa được viết.

Quy tắc sửa đổi:
- Mọi thay đổi với tài liệu này phải commit thành một sửa đổi có ghi lý do, không sửa lặng lẽ.
- Khi tập kiểm tra đã có mẫu đầu tiên, mục 3, 4 và 6 không được đổi nữa.

## 1. Vì sao cần đăng ký trước

Luật mặc định hiện tại trong `src/zip_fingerprint/ooxml.py` (`DEFAULT_OOXML_RULES`) suy từ các giả
thuyết H1–H6 của [ooxml-provenance-extension.md](ooxml-provenance-extension.md), chưa được đo. Trên
các mẫu đã thu thập, luật này sai ở hai nhóm:

- **LibreOffice 26.8.3.1:** 10/10 mẫu bị phân loại thành `Google Docs/Sheets`
  ([báo cáo #47](../evaluation/ooxml-libreoffice-corpus-2026-12-03.md)).
- **WPS Office 12.1:** 5/5 mẫu bị phân loại thành `python-docx/openpyxl`, vì chưa có luật cho
  WPS ([báo cáo #48](../evaluation/ooxml-manual-corpus-2026-12-08.md)).

Luật mới ở mục 3 được rút ra từ **chính các mẫu đó**. Kết quả của classifier trên cả 40 mẫu
hiện có đều đã được xem, nên cả 40 mẫu chỉ được dùng làm **tập phát triển**. Con số nghiệm thu
lấy từ một **tập kiểm tra mới**, sinh sau commit chứa tài liệu này.

## 2. Tập phát triển

| Phần mềm | Phiên bản | Mẫu | Run / nguồn | Bằng chứng (prerelease) |
| --- | --- | --- | --- | --- |
| Microsoft Word | 16.0 (COM) | 5 | `run-89a3e12c` | `evidence-ph8-ooxml-2026-12-01` |
| Microsoft Excel | 16.0 (COM) | 5 | `run-89a3e12c` | `evidence-ph8-ooxml-2026-12-01` |
| python-docx | 1.2.0 | 5 | `run-97809178` | `evidence-ph8-ooxml-2026-12-01` |
| openpyxl | 3.1.5 | 5 | `run-97809178` | `evidence-ph8-ooxml-2026-12-01` |
| LibreOffice Writer | 26.8.3.1 | 5 | `run-ae83de30` | `evidence-ph8-ooxml-libreoffice-2026-12-03` |
| LibreOffice Calc | 26.8.3.1 | 5 | `run-ae83de30` | `evidence-ph8-ooxml-libreoffice-2026-12-03` |
| WPS Office Writer | 12.1.0.29681 | 3 | thủ công | `evidence-ph8-ooxml-manual-2026-12-08` |
| WPS Office Spreadsheets | 12.1.0.29681 | 2 | thủ công | `evidence-ph8-ooxml-manual-2026-12-08` |
| Google Docs | web, 08/12/2026 | 3 | thủ công | `evidence-ph8-ooxml-manual-2026-12-08` |
| Google Sheets | web, 08/12/2026 | 2 | thủ công | `evidence-ph8-ooxml-manual-2026-12-08` |

Tổng cộng 40 mẫu, SHA-256 đều khác nhau. Các mẫu tampering của #51 cũng thuộc tập phát triển.

### 2.1 Quan sát

Mỗi phần mềm cho đúng một bộ giá trị trên mọi mẫu của nó. Giá trị đọc bằng `OOXMLFeatureExtractor`
trên commit `990fa71`.

| Phần mềm | `has_data_descriptor` | `content_types_first` | `all_dos_epoch_1980` | `version_made_by` | `compression_methods` | `deflate_gp_flags` | `lfh_extra_field_ids` | Có entry `docProps/` |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| MS Word | False | True | True | [45] | [0, 8] | [6] | [0xA220] | có |
| MS Excel | False | True | True | [45] | [8] | [6] | [0xA220] | có |
| python-docx | False | True | False | [20] | [8] | [0] | [] | có |
| openpyxl | False | **False** | False | [20] | [8] | [0] | [] | có |
| LibreOffice Writer/Calc | True | False | False | [20] | [8] | [0] | [] | có |
| WPS Writer/Spreadsheets | False | True | False | [20] | **[0, 8]** | [0] | [] | có |
| Google Docs/Sheets | True | False | False | [20] | [8] | [0] | [] | **không** |

Hai cặp khó tách:
- **LibreOffice và Google** giống nhau ở mọi trường header ZIP. Chỉ khác ở việc gói có phần
  `docProps/` hay không: Google không ghi `docProps`.
- **WPS và python-docx** chỉ khác ở `compression_methods`: WPS lưu một số entry ở dạng stored
  (method 0).

Các quan sát khác **không** được dùng làm luật vì dễ thay đổi hoặc phụ thuộc thời điểm:
- WPS ghi timestamp cố định `2012-07-02 09:52:14`;
- Google ghi giờ xuất file theo múi giờ Thái Bình Dương;
- thứ tự entry đầu tiên;
- mọi nội dung trong `docProps/app.xml`.

## 3. Bộ luật được chốt

Các luật trong bảng thay `DEFAULT_OOXML_RULES`. Cách chấm điểm giữ nguyên:
- `score = số điều kiện khớp / số điều kiện của luật`;
- đồng hạng thì kết quả là `ambiguous`;
- điểm cao nhất dưới `min_score = 0.5` thì kết quả là `unknown`;
- điểm không phải xác suất đã hiệu chuẩn.

Ô `—` nghĩa là luật không xét điều kiện đó.

| Nhãn | `has_data_descriptor` | `content_types_first` | `all_dos_epoch_1980` | `version_made_by_values` | `compression_methods` | `deflate_gp_flags` | `lfh_extra_field_ids` | `has_docprops_part` |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Microsoft Office | False | True | True | (45,) | — | (6,) | (0xA220,) | — |
| python-docx/openpyxl | False | — | False | (20,) | (8,) | (0,) | () | — |
| WPS Office | False | True | False | (20,) | (0, 8) | (0,) | () | — |
| LibreOffice | True | False | False | (20,) | (8,) | (0,) | () | True |
| Google Docs/Sheets | True | False | False | (20,) | (8,) | (0,) | () | False |

`rule_source` của mỗi luật ghi run và prerelease của tập phát triển (mục 2), không ghi "hypothesis".

### 3.1 Thay đổi trong code

- Thêm trường `has_docprops_part` vào `OOXMLFeatureVector`. Giá trị là `True` khi có ít nhất một
  entry mà tên đã chuẩn hóa bắt đầu bằng `docprops/` (không phân biệt hoa thường). Trường này được
  thêm vào `to_dict()`. Không đổi hay bỏ trường nào đang có.
- Thêm vào `OOXMLRule` ba trường tùy chọn, mặc định `None` (không chấm):
  - `expected_version_made_by` so khớp đúng tuple `version_made_by_values`;
  - `expected_compression_methods` so khớp đúng tuple `compression_methods`;
  - `has_docprops_part` so khớp giá trị boolean.
- Không sửa `OOXMLTamperingDetector`. Phát hiện tampering dùng nhãn của classifier mới. Hàm
  `_normalize_app_family` đã có nhánh `WPS Office`.

### 3.2 Điều kiện của bản triển khai

- Trên tập phát triển, luật mới phải phân loại đúng 40/40. Nếu không, phải sửa tài liệu này trước
  khi sinh mẫu kiểm tra đầu tiên, kèm lý do.
- Cũng trước mẫu kiểm tra đầu tiên, chạy lại `OOXMLTamperingDetector` trên các mẫu của #51 và ghi
  thay đổi so với báo cáo #51. Đây là tập phát triển nên được phép xem.
- Nếu khi triển khai phát hiện định nghĩa ở mục 3 sai (ví dụ trường đọc nhầm), được sửa tài liệu
  này **trước** khi sinh mẫu kiểm tra đầu tiên, kèm lý do.

## 4. Nhãn thật

Nhãn thật lấy từ `software.name` trong catalogue `ooxml-corpus/v1`:

| `software.name` | Nhãn |
| --- | --- |
| Microsoft Word, Microsoft Excel | Microsoft Office |
| python-docx, openpyxl | python-docx/openpyxl |
| LibreOffice Writer, LibreOffice Calc | LibreOffice |
| WPS Office Writer, WPS Office Spreadsheets | WPS Office |
| Google Docs, Google Sheets | Google Docs/Sheets |

Mẫu có `status` khác `generated` không được đánh giá, nhưng vẫn được báo cáo.

## 5. Tập kiểm tra

Tập kiểm tra được sinh sau commit chứa tài liệu này, trên cùng máy với tập phát triển (Windows 11
10.0.26300) và cùng phiên bản phần mềm. Nội dung dùng số mẫu khác với tập phát triển, nên không
mẫu nào trùng byte.

| Phần mềm | Mẫu | Cách sinh | Nội dung |
| --- | --- | --- | --- |
| Microsoft Word, Microsoft Excel, LibreOffice Writer, LibreOffice Calc, python-docx, openpyxl | 5 mỗi phần mềm (30) | `scripts/generate_ooxml_corpus.py`, một run, đánh số 06–10 (cần thêm tùy chọn `--start-index`) | Nguồn trung tính, đánh số #06–#10 |
| WPS Office Writer | 2 | Thủ công, như #48 | `nguon_van_ban_04`, `05` |
| WPS Office Spreadsheets | 3 | Thủ công, như #48 | `nguon_bang_tinh_03`, `04`, `05` |
| Google Docs | 2 | Thủ công qua trình duyệt, như #48 | `nguon_van_ban_04`, `05` |
| Google Sheets | 3 | Thủ công qua trình duyệt, như #48 | `nguon_bang_tinh_03`, `04`, `05` |

Tổng cộng 40 mẫu, mỗi nhãn ở mục 4 có ít nhất 5 mẫu.

Quy tắc:
- Mỗi mẫu được sinh **một lần**.
- Chỉ làm lại khi có lỗi vận hành (công cụ báo lỗi hoặc quá thời gian), hoặc khi file không qua
  kiểm `docProps` vì lộ thông tin cá nhân. Lần làm lại phải được ghi lại.
- Không làm lại một mẫu vì kết quả phân loại của nó. Không ai chạy classifier trên mẫu kiểm tra
  trước bước đánh giá ở mục 6.
- Thao tác thủ công giống hệt quy trình của #48. Người làm thao tác biết luật, nhưng quy trình
  không có bước nào cho phép chọn hay sửa cấu trúc ZIP.
- Trước khi đánh giá, SHA-256 của `ooxml_metadata.json` và `SHA256SUMS.txt` của tập kiểm tra
  được đăng trên #50.

## 6. Đánh giá

- **Evaluator:** `experiments/evaluate_ooxml.py`, viết theo TDD trước khi sinh tập kiểm tra.
  Evaluator đọc một hoặc nhiều catalogue, gán nhãn thật theo mục 4, rồi phân loại từng mẫu bằng
  CLI `zip-fingerprint ooxml`.
- **Chạy một lần duy nhất** trên tập kiểm tra.
- **Chỉ số chính** là accuracy: số mẫu có `status = classified` và nhãn dự đoán đúng, chia cho
  tổng số mẫu. Mẫu `ambiguous`, `unknown` hoặc `not_opc` tính là sai.
- **Ngưỡng:** accuracy ≥ 95 %, tức ít nhất 38/40 mẫu nếu đủ 40.
- **Báo cáo kèm:**
  - ma trận nhầm lẫn (nhãn thật × {5 nhãn, ambiguous, unknown, not_opc});
  - accuracy theo từng nhãn;
  - **candidate coverage**: tỉ lệ mẫu có nhãn thật nằm trong nhóm ứng viên điểm cao nhất (tính cả
    khi đồng hạng);
  - số liệu trên tập SHA-256 duy nhất;
  - chỉ số phụ, không tính vào ngưỡng: tỉ lệ `tampering_suspected` trên tập kiểm tra (đây đều là
    mẫu gốc, không bị sửa).

### 6.1 Điểm dừng

- **Đạt ngưỡng:** đề nghị đóng #50 sau khi PR được merge.
- **Không đạt:** vẫn công bố kết quả và #50 giữ mở. Không chỉnh luật dựa trên tập kiểm tra này.
  Mọi luật mới sau đó cần một tập kiểm tra mới và một đăng ký trước mới.

## 7. Giới hạn đã biết trước

- Tập kiểm tra dùng cùng máy, cùng phiên bản phần mềm và cùng nguồn nội dung với tập phát triển.
  Nó đo độ ổn định của luật trên các lần tạo mới, **không** đo khả năng tổng quát sang phiên bản
  khác (ví dụ LibreOffice 7.x, Office cho Mac hay WPS Linux).
- Ranh giới LibreOffice–Google và WPS–python-docx chỉ dựa vào một điều kiện mỗi cặp.
- Mẫu Google đi qua bước chuyển đổi từ ODF. Chưa có mẫu soạn trực tiếp trên Google.

## 8. Kết quả kiểm trước khi sinh tập kiểm tra (bổ sung 08/12/2026)

Phần này chỉ ghi kết quả của §3.2. Mục 3, 4 và 6 không thay đổi.

- **Tập phát triển:** `experiments/evaluate_ooxml.py` cho accuracy 40/40, candidate coverage
  40/40, accuracy theo từng nhãn đều 100 %. Có 10 bản ghi `failed` của run `run-0df256a6`
  (MS Office, trước bản sửa COM ở #47) không được đánh giá.
- **Chỉ số phụ trên tập phát triển:** 5 mẫu python-docx bị `tampering_suspected`. Nguyên nhân là
  `app.xml` của template mặc định python-docx ghi "Microsoft Macintosh Word", nên
  `app_xml_structure_mismatch` xảy ra. Hành vi này có từ trước bản sửa, vì luật cũ cũng phân loại
  các mẫu này là python-docx/openpyxl. Theo §3.1, detector không được sửa.
- **Mẫu tampering của #51:**
  - Phát hiện tampering không đổi: bản gốc sạch, cả bốn kịch bản vẫn bị gắn cờ với đúng các mã
    cảnh báo cũ.
  - Nhãn dự đoán đổi ở hai mẫu đóng gói lại bằng WinRAR và 7-Zip (kịch bản b): trước là
    `python-docx/openpyxl`, nay là `WPS Office`. Cả hai nhãn đều không phải nhãn thật, vì bộ luật
    không có lớp cho trình nén.
  - Hai kịch bản a và c vẫn là `python-docx/openpyxl`.
