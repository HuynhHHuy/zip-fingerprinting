# Đăng ký trước: sửa dương tính giả tampering trên docx gốc của python-docx (#72)

**Ngày:** 08/12/2026
**Issue:** #72 (`PH8-OOXML-005`)
**Commit nền:** `7d04da9` (main sau khi merge #71)

Tài liệu này được commit **trước** khi viết code sửa và trước khi sinh tập kiểm tra. Mọi thay đổi
sau commit này phải được ghi thành phụ lục, kèm lý do.

## 1. Vấn đề và số đo trên tập phát triển

`OOXMLTamperingDetector` báo `app_xml_structure_mismatch` khi họ phần mềm ghi trong
`docProps/app.xml` khác nhãn cấu trúc ZIP. python-docx chép nguyên `docProps/app.xml` từ template
mặc định của nó. File này ghi `<Application>Microsoft Macintosh Word</Application>`, nên mọi docx
gốc của python-docx đều bị gắn cờ.

Đo trên commit `7d04da9`, trên mọi mẫu gốc đã có:

| Nhóm (tập phát triển) | `tampering_suspected` |
| --- | --- |
| python-docx gốc (#50: 5 phát triển + 5 kiểm tra) | **10/10** |
| Các phần mềm khác (MS Word/Excel, LibreOffice Writer/Calc, openpyxl, WPS, Google) | 0/80 |
| Mẫu gốc Word của #51 (`original_word.docx`) | 0/1 |
| Mẫu bị sửa của #51 (a, b WinRAR, b′ 7-Zip, c) | 4/4 |

Mọi mẫu trên đây đã được xem, nên chúng là **tập phát triển** của #72. Tập kiểm tra của #50 cũng
không còn là tập giữ riêng.

Quan sát dùng để thiết kế (đều trên tập phát triển):
- `docProps/app.xml` của 10 mẫu python-docx giống hệt nhau từng byte, SHA-256
  `be664981c3141cddfc59362beb287ebf20d0773660e2dd6faac5968a5930a081` (1 132 byte). Đây chính là
  file `docx/templates/default-docx-template/docProps/app.xml` của python-docx 1.2.0. Bản 0.8.11
  (sdist trên PyPI) có cùng hash.
- File đó ghi `AppVersion` 14.0000, `Words` 0 và `Characters` 0 dù tài liệu có nội dung.
- `app.xml` của Word 16.0 ghi `Microsoft Office Word`, `AppVersion` 16.0000 và số đếm thật.
- openpyxl ghi `Microsoft Excel Compatible / Openpyxl 3.1.5`. Chuỗi này đã được xếp đúng họ, nên
  không bị ảnh hưởng.

## 2. Cách sửa được chốt

**Quy tắc.** Detector **không** tạo cảnh báo `app_xml_structure_mismatch` khi cả ba điều kiện sau
đều đúng:
1. classifier cho `status = classified` và `predicted_software = "python-docx/openpyxl"`;
2. có `docProps/app.xml` và đọc được;
3. SHA-256 của nguyên byte `docProps/app.xml` bằng đúng hash template ở mục 1.

Khi đó detector thêm một **ghi chú** (không phải cảnh báo) `app_xml_library_default_template`,
với căn cứ là hash và nhãn cấu trúc. Ghi chú không bật `tampering_suspected`.

**Lý do chọn so khớp nguyên byte**, thay vì chữ ký ngữ nghĩa (`Application` + `AppVersion` + số
đếm bằng 0):
- Đây là thay đổi hẹp nhất. Nó chỉ bỏ qua đúng file mà thư viện tự chép, và đã ổn định từ 0.8.11
  đến 1.2.0.
- Một file `app.xml` do Word ghi rồi bị script sửa sẽ không khớp, nên kịch bản (a) của #51 vẫn bị
  phát hiện.
- Đổi lại, một bản python-docx khác template, hoặc tài liệu python-docx tạo từ template riêng của
  người dùng, vẫn sẽ bị gắn cờ. Báo cáo sẽ ghi đây là giới hạn.

**Các cảnh báo khác không đổi.** `archiver_repack_signature`, `mixed_version_made_by` và
`mixed_dos_epoch_1980` vẫn được kiểm như cũ, kể cả khi điều kiện trên đúng.

### 2.1 Thay đổi trong code

- `OOXMLSemanticMetadata` thêm trường `sha256: Optional[str]`, là SHA-256 của nguyên byte
  `docProps/app.xml` khi đọc được. Trường này có trong JSON của `semantic_metadata`.
- `OOXMLTamperingReport` thêm `notes: Tuple[OOXMLTamperingWarning, ...]`, mặc định rỗng. JSON có
  thêm khóa `notes`. Các khóa đang có giữ nguyên. Đầu ra text in thêm dòng `Note: …`.
- Hằng `PYTHON_DOCX_DEFAULT_APP_XML_SHA256` ghi hash ở mục 1, kèm nguồn.
- Không đổi luật phân loại của #50.

## 3. Tập kiểm tra (sinh sau commit này)

Sinh một lần trên máy hiện tại (Windows 11 10.0.26300, Word 16.0, python-docx 1.2.0), dùng nguồn
trung tính đánh số #11–#15.

| Nhóm | Mẫu | Cách sinh | Kỳ vọng |
| --- | --- | --- | --- |
| T1: python-docx gốc | 5 | `generate_ooxml_corpus.py --tool python_docx --start-index 11 --count 5` | không bị gắn cờ |
| T2: Word gốc | 5 | `generate_ooxml_corpus.py --tool ms_word --start-index 11 --count 5` | không bị gắn cờ |
| Va: sửa XML + `zipfile` | 5 | từ mỗi mẫu T2: sửa `word/document.xml`, nén lại bằng `zipfile` (như #51 a) | bị gắn cờ |
| Vc: giả `app.xml` | 5 | từ mỗi mẫu T2: đặt `Application` thành `LibreOffice/24.8.3`, nén lại bằng `zipfile` (như #51 c) | bị gắn cờ |
| Vp: sửa bằng python-docx | 5 | từ mỗi mẫu T2: mở bằng python-docx, thêm một đoạn, lưu | bị gắn cờ |
| Ve: né tránh (chỉ báo cáo) | 5 | như Va, nhưng thay `app.xml` bằng đúng file template python-docx | dự kiến **không** bị gắn cờ, đây là giới hạn đã biết |

Các biến thể được sinh bằng script mới `experiments/ooxml_tampering_variants.py`, viết theo TDD
trước khi sinh tập kiểm tra. Script này chỉ đọc mẫu T2, không chạy detector.

Quy tắc:
- Mỗi mẫu được sinh **một lần**. Chỉ làm lại khi có lỗi vận hành, và phải ghi lại.
- Không chạy detector trên tập kiểm tra trước bước đánh giá ở mục 4.
- Trước khi đánh giá, SHA-256 của catalogue và `SHA256SUMS.txt` của tập kiểm tra được đăng trên #72.

## 4. Đánh giá

**Evaluator:** script mới `experiments/evaluate_ooxml_tampering.py`, viết theo TDD. Nó gọi CLI
`zip-fingerprint ooxml` cho từng file và đếm `tampering_suspected` theo nhóm. Chạy **một lần** trên
tập kiểm tra.

**Tiêu chí đạt**, cần đúng tất cả:
- T1: 0/5 bị gắn cờ;
- T2: 0/5 bị gắn cờ;
- Va, Vc, Vp: mỗi nhóm 5/5 bị gắn cờ.

**Báo cáo kèm, không tính vào tiêu chí:**
- Ve: số mẫu bị gắn cờ. Kỳ vọng 0/5, tức là cách né tránh thành công.
- Hồi quy trên tập phát triển (mục 1), đo lại sau khi sửa. Kỳ vọng: python-docx 0/10, phần mềm khác
  0/80, các mẫu bị sửa của #51 4/4 với cùng danh sách cảnh báo.
- Danh sách mã cảnh báo và ghi chú của từng mẫu.

**Điểm dừng.**
- Đạt: đề nghị đóng #72 sau khi PR được merge.
- Không đạt: vẫn công bố kết quả, #72 giữ mở. Không chỉnh quy tắc dựa trên tập kiểm tra này.

## 5. Giới hạn đã biết trước

- Ai sửa tài liệu cũng có thể chép đúng `app.xml` template của python-docx để tránh cảnh báo (nhóm
  Ve). Lúc đó chỉ còn các cảnh báo cấu trúc khác.
- Tài liệu python-docx tạo từ template riêng (`Document("mau.docx")`) mang `app.xml` của template
  đó và vẫn có thể bị gắn cờ.
- Chỉ đo trên Windows và python-docx 1.2.0. Mỗi nhóm chỉ có 5 mẫu.
