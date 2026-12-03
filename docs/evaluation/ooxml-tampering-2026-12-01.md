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
2. **Kịch bản (b) ban đầu dùng WinRAR:** Máy thử nghiệm ngày 01/12 chưa cài 7-Zip nên đã dùng WinRAR 6.22 (`-afzip`). Mẫu nén lại bằng 7-Zip, đúng như checklist `#51`, đã được bổ sung ngày 03/12 ở mục 4.
3. **Không commit bytes `.docx`:** Các tệp `.docx` mẫu được giữ ngoài Git để đóng gói kèm `SHA256SUMS.txt` trên prerelease.

---

## 4. Bổ sung 03/12/2026: kịch bản (b) nén lại bằng 7-Zip

**Môi trường:** Windows 11 10.0.26300, Python 3.11.9, 7-Zip 26.04 (x64), `7z.exe` SHA-256 `95fff19b…`
(không có chữ ký Authenticode).
**Commit đo:** `e81053b`.

**Cách tạo.** Đầu vào là chính `original_word.docx` (`7fafb9732892`) trong prerelease
`evidence-ph8-ooxml-2026-12-01`. Giải nén vào một thư mục rỗng bằng `7z x`, rồi nén lại bằng
`7z a -tzip scenario_b_7zip_repack.docx .` với tùy chọn mặc định. Mẫu chỉ được tạo và đo một lần.

Mẫu thu được là `scenario_b_7zip_repack.docx`: SHA-256 `a97fa11f58e3`, 13 650 byte. File này:
- có `version_made_by` = 63 trên mọi entry và extra field `0x000A` trong CDH;
- có thêm 6 entry thư mục (`docProps/`, `word/`, …), mang thời gian lúc nén. Các entry file giữ
  timestamp 1980-01-01 của Word;
- đặt `[Content_Types].xml` ở vị trí 15/18 thay vì đầu tiên;
- vẫn mở được bằng `python-docx`.

| Kịch bản | `docProps/app.xml` (claimed) | Phân loại cấu trúc | `tampering_suspected` | Cảnh báo (`warnings`) | Kết luận |
| --- | --- | --- | --- | --- | --- |
| **(b′) 7-Zip repack** | `Microsoft Office Word` | `python-docx/openpyxl` | `True` | `app_xml_structure_mismatch`, `archiver_repack_signature`, `mixed_dos_epoch_1980` | Đúng (True Positive) |

Căn cứ của từng cảnh báo:
- `archiver_repack_signature`: `version_made_by_values=[63]; cdh_extra_field_ids=[10]`.
- `mixed_dos_epoch_1980`: `has_dos_epoch_1980=True; all_dos_epoch_1980=False`. Cảnh báo này đến
  **chỉ từ các entry thư mục** do 7-Zip thêm vào. Nếu nén mà không có entry thư mục, cảnh báo này
  có thể không xuất hiện. Lần đo này không thử biến thể đó.

**Đo lại 4 mẫu cũ trên `e81053b`.** Cả 4 mẫu cho đúng kết quả đã ghi ở mục 2: cùng nhãn phân loại,
cùng `tampering_suspected`, cùng danh sách cảnh báo. Tổng cộng **5/5 đúng**: 1 đối chứng âm và 4
mẫu bị sửa, gồm hai biến thể của (b).

**Giới hạn.**
- Nhãn cấu trúc `python-docx/openpyxl` của mẫu 7-Zip không phải công cụ thật. Ma trận luật OOXML
  không có nhãn cho archiver, nên chỉ có cảnh báo `archiver_repack_signature` nói đúng nguồn gốc
  (7-Zip/WinRAR). Không thể dùng nhãn phân loại để nói tài liệu do phần mềm nào ghi.
- Mỗi kịch bản chỉ có một mẫu, nên đây không phải đánh giá thống kê.

**Bằng chứng.** Prerelease
[`evidence-ph8-ooxml-tampering-7zip-2026-12-03`](https://github.com/HuynhHHuy/zip-fingerprinting/releases/tag/evidence-ph8-ooxml-tampering-7zip-2026-12-03)
chứa `ph8-ooxml-tampering-7zip-2026-12-03.zip`, với SHA-256 `bf00fb4c…`. Trong đó có mẫu 7-Zip,
`results.json` (kết quả cả 5 mẫu), `procedure.json`, log của `7z a` (đã thay đường dẫn cục bộ bằng
`<work>/`) và `SHA256SUMS.txt`. Manifest nằm ở
[evidence/ooxml-tampering-7zip-2026-12-03.json](evidence/ooxml-tampering-7zip-2026-12-03.json).
