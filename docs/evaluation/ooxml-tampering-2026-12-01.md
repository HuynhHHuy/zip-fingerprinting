# Báo cáo Thử nghiệm Phát hiện Tài liệu OOXML Bị Sửa Đổi (`PH8-OOXML-004`, #51)

**Ngày thực hiện:** 01/12/2026  
**Môi trường:** Windows 10.0.26200, Python 3.13.9, Microsoft Word 16.0 (COM), WinRAR 6.22.0  
**Commit đo:** `d29ec8e` (`zip-fingerprint ooxml` / `OOXMLTamperingDetector`)

---

## 1. Mẫu gốc và 3 kịch bản sửa đổi

Mẫu gốc là tệp `.docx` native sinh bằng Microsoft Word 16.0 (`ms_word_01.docx`, đã làm sạch `docProps` bằng `RemoveDocumentInformation(8)`):

| Kịch bản | Tệp | SHA-256 (12 ký tự đầu) | Cách tạo |
| --- | --- | --- | --- |
| **Đối chứng âm (gốc)** | `original_word.docx` | `7fafb9732892` | MS Word 16.0 native |
| **(a) Sửa XML + `zipfile`** | `scenario_a_zipfile_edit.docx` | `078a5bf305c6` | Sửa `word/document.xml` bằng script Python và nén lại bằng `zipfile.ZipFile` (`ZIP_DEFLATED`) |
| **(b) Nén lại bằng archiver** | `scenario_b_winrar_repack.docx` | `d932567ba6bb` | Giải nén và nén lại bằng `WinRAR.exe a -afzip` *(ghi chú: máy không cài 7-Zip nên dùng WinRAR 6.22 làm archiver thay thế)* |
| **(c) Giả mạo `app.xml`** | `scenario_c_spoofed_app_xml.docx` | `9f34b86034be` | Thay `docProps/app.xml` thành `<Application>LibreOffice/24.8.3</Application>` và nén lại bằng `zipfile` |

---

## 2. Kết quả đo `OOXMLClassifier` & `OOXMLTamperingDetector`

| Kịch bản | `docProps/app.xml` (claimed) | Phân loại cấu trúc | `tampering_suspected` | Cảnh báo (`warnings`) | Kết luận |
| --- | --- | --- | --- | --- | --- |
| **Gốc (Word 16.0)** | `Microsoft Office Word` | `Microsoft Office` | `False` | *(không có)* | Đúng (True Negative) |
| **(a) `zipfile` edit** | `Microsoft Office Word` | `python-docx/openpyxl` | `True` | `app_xml_structure_mismatch` | Đúng (True Positive) |
| **(b) WinRAR repack** | `Microsoft Office Word` | `python-docx/openpyxl` | `True` | `app_xml_structure_mismatch`, `archiver_repack_signature` | Đúng (True Positive) |
| **(c) Spoof `app.xml`** | `LibreOffice/24.8.3` | `python-docx/openpyxl` | `True` | `app_xml_structure_mismatch` | Đúng (True Positive) |

- **Kết quả tổng hợp:** 4/4 trường hợp (1 đối chứng âm + 3 kịch bản sửa đổi) đều được phân loại đúng, mỗi cảnh báo đều kèm căn cứ (`basis`) từ so sánh `semantic_metadata.application`, `predicted_software`, và `cdh_extra_field_ids` (`0x000A` NTFS của WinRAR).

---

## 3. Giới hạn đã biết

1. **Ghi lại toàn bộ file nhất quán:** Nếu phần mềm sửa tài liệu ghi lại toàn bộ gói ZIP nhất quán với chính `docProps/app.xml` mà nó khai báo (ví dụ mở bằng LibreOffice và lưu lại hoàn chỉnh bằng LibreOffice), có thể không còn dấu vết cấu trúc nào để phát hiện chỉnh sửa.
2. **Thay thế 7-Zip ở kịch bản (b):** Máy thử nghiệm chưa cài 7-Zip nên đã dùng WinRAR 6.22 (`-afzip`); cần bổ sung thêm mẫu nén lại bằng 7-Zip khi có môi trường cài 7-Zip để khớp đầy đủ checklist `#51`.
3. **Không commit bytes `.docx`:** Các tệp `.docx` mẫu được giữ ngoài Git để đóng gói kèm `SHA256SUMS.txt` trên prerelease.
