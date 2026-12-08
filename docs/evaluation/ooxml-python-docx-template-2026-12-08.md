# Sửa dương tính giả tampering trên docx gốc của python-docx (`PH8-OOXML-005`, #72)

**Ngày thực hiện:** 08/12/2026
**Môi trường:** Windows 11 10.0.26300, Python 3.11.9, Microsoft Word 16.0, python-docx 1.2.0.
**Đăng ký trước:** [docs/research/ooxml-072-preregistration.md](../research/ooxml-072-preregistration.md)
(commit `a3aff75`).
**Code sửa và evaluator:** commit `e43b1fc`, không đổi trong lúc đánh giá.

## 1. Thay đổi

`OOXMLTamperingDetector` không báo `app_xml_structure_mismatch` khi:
- cấu trúc ZIP được phân loại là `python-docx/openpyxl`, **và**
- `docProps/app.xml` trùng từng byte với file template mặc định của python-docx (SHA-256
  `be664981…`, giống nhau ở python-docx 0.8.11 và 1.2.0).

Thay vào đó, detector ghi ghi chú `app_xml_library_default_template`, kèm hash và nhãn cấu trúc làm
căn cứ. Ghi chú không bật `tampering_suspected`. Các cảnh báo cấu trúc khác vẫn được kiểm như cũ.

Thay đổi ở đầu ra:
- JSON thêm `semantic_metadata.sha256` và `tampering.notes`. Các khóa cũ giữ nguyên.
- Đầu ra text thêm dòng `Note: …`.

## 2. Kết quả trên tập kiểm tra (chạy một lần)

Hash của tập kiểm tra đã được đăng trên #72 trước khi chạy. Cột "Trước khi sửa" là phép so sánh
**sau đánh giá**, không thuộc tiêu chí: detector ở commit `7d04da9` chạy trên cùng các file.

| Nhóm | Mẫu | Kỳ vọng | Sau khi sửa | Đạt | Trước khi sửa (`7d04da9`) |
| --- | --- | --- | --- | --- | --- |
| T1: python-docx gốc | 5 | không gắn cờ | **0/5** | ✓ | 5/5 |
| T2: Word gốc | 5 | không gắn cờ | **0/5** | ✓ | 0/5 |
| Va: sửa XML + `zipfile` | 5 | gắn cờ | **5/5** | ✓ | 5/5 |
| Vc: giả `app.xml` (LibreOffice) | 5 | gắn cờ | **5/5** | ✓ | 5/5 |
| Vp: sửa bằng python-docx | 5 | gắn cờ | **5/5** | ✓ | 5/5 |
| Ve: né tránh bằng `app.xml` template (chỉ báo cáo) | 5 | — | 0/5 | — | 5/5 |

**Tiêu chí đã đăng ký: đạt.**
- T1 không còn dương tính giả. Cả 5 mẫu mang ghi chú `app_xml_library_default_template`.
- Va, Vc và Vp đều bị gắn cờ, chỉ do một cảnh báo `app_xml_structure_mismatch`. Không mẫu nào trong
  ba nhóm này có thêm cảnh báo cấu trúc khác.
- Cấu trúc ZIP của mọi biến thể được phân loại là `python-docx/openpyxl`. Bản thân python-docx khi
  lưu cũng dùng `zipfile`, nên ở mức cấu trúc ZIP không phân biệt được "python-docx tạo" với "script
  sửa".

**Cái giá của bản sửa.** Nhóm Ve đúng như dự kiến trong bản đăng ký: trước khi sửa, cả 5 mẫu Ve bị
phát hiện; sau khi sửa thì không mẫu nào. Người sửa tài liệu bằng script chỉ cần chép
`app.xml` template của python-docx vào là tránh được cảnh báo duy nhất còn lại. Như vậy bản sửa đổi
5/5 dương tính giả trên tài liệu gốc lấy một đường né tránh đã biết. Trước đây, đường né tránh đó
chỉ là đổi `app.xml` thành một chuỗi python-docx bất kỳ (xem
`test_tampering_detector_clean_when_consistent_rewrite`), nên mức độ dễ né gần như không đổi.

## 3. Hồi quy trên tập phát triển

Các mẫu đã xem trước khi đăng ký, đo lại trên `e43b1fc`:

| Nhóm | Trước | Sau |
| --- | --- | --- |
| python-docx gốc (#50) | 10/10 | **0/10** |
| MS Word/Excel, LibreOffice, openpyxl, WPS, Google gốc | 0/80 | 0/80 |
| Mẫu bị sửa của #51 (a, b WinRAR, b′ 7-Zip, c) | 4/4 | 4/4, cùng mã cảnh báo |
| Mẫu Word gốc của #51 | 0/1 | 0/1 |

Toàn bộ test của repo pass trên máy: 651 pass, 4 skip.

## 4. Giới hạn

- **Né tránh:** xem mục 2 (nhóm Ve). Với tài liệu chỉ bị sửa nội dung rồi nén lại bằng `zipfile`,
  `app.xml` là dấu hiệu duy nhất mà detector có. Mọi cách sửa `app.xml` cho khớp với cấu trúc ZIP
  đều xóa được dấu hiệu này.
- Tài liệu python-docx tạo từ template riêng (`Document("mau.docx")`) mang `app.xml` của template
  đó và vẫn có thể bị gắn cờ. Trường hợp này chưa được đo.
- Hash chỉ được kiểm trên python-docx 0.8.11 và 1.2.0. Nếu một bản sau đổi template, mẫu gốc của bản
  đó sẽ lại bị gắn cờ cho đến khi bổ sung hash.
- Chỉ đo trên Windows. Mỗi nhóm có 5 mẫu.

## 5. Kết luận

Theo điểm dừng ở mục 4 của bản đăng ký, bản sửa **đạt**. Đề nghị đóng #72 sau khi PR được merge.

## 6. Bằng chứng

Prerelease
[`evidence-ph8-ooxml-072-2026-12-08`](https://github.com/HuynhHHuy/zip-fingerprinting/releases/tag/evidence-ph8-ooxml-072-2026-12-08)
chứa:
- `ph8-ooxml-072-test-2026-12-08.zip`: 30 mẫu, hai catalogue, metadata run, `variants.json`,
  `REDACTIONS.json` và `SHA256SUMS.txt`;
- `tampering-eval.json`: báo cáo của evaluator;
- `posthoc-old-detector.json`: so sánh với detector trước khi sửa.

Manifest nằm ở
[evidence/ooxml-python-docx-template-2026-12-08.json](evidence/ooxml-python-docx-template-2026-12-08.json).
