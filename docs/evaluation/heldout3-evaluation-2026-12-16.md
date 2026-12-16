# Đánh giá trên tập kiểm tra `heldout3`: #78 (16/12/2026)

## Kết quả

**Bản sửa được giữ.** Với catalog bài báo, độ chính xác công cụ Windows tăng từ **9/17** (code cũ,
C2) lên **11/17** (có bản sửa, C1). Theo điểm dừng mục 5 của
[đăng ký trước #78](../research/eval-002-b2-unicode-variant-preregistration.md), C1 không tệ hơn C2
nên bản sửa ở lại trong code.

| # | Catalog | Cài đặt | Công cụ Windows | OS, mẫu trong catalog |
| --- | --- | --- | --- | --- |
| **C1** | Bài báo | **có bản sửa** | **11/17 = 64,7 %** | 15/17 |
| C2 | Bài báo | cũ (`39fffa7`) | 9/17 = 52,9 % | 15/17 |
| C3 | Bài báo + tự đo vòng 2 | có bản sửa | 17/17 = 100 % | 23/23 |
| C4 | Bài báo + tự đo vòng 2 | cũ (`39fffa7`) | 17/17 = 100 % | 23/23 |

- **C1 và C2 chỉ khác nhau ở 2 mẫu WinZip.** C2 trả `AMBIGUOUS` (7-Zip/WinZip) cho cả hai, còn C1
  nhận đúng WinZip. Ở 21 mẫu còn lại, top-1 của C1 và C2 giống nhau.
- **Ngưỡng ≥ 90 % của C1 không đạt.** Ngưỡng này chỉ để tham khảo, không phải điều kiện đóng issue.
- **C3 = C4.** Catalog vòng 2 đã nhận đúng mọi mẫu khi chưa có bản sửa, nên bản sửa không đổi top-1
  ở đây. PowerShell, một profile chỉ có trong catalog tự đo, đúng 6/6.
- **Ngưỡng OS** có trạng thái `insufficient_coverage` ở C3 và C4, vì tập này chỉ có Windows (mục 3.2).
  C1 và C2 thiếu 2 mẫu Bandizip 6.29 trả `UNKNOWN`.

## 1. Quy trình

- **Đăng ký trước:** [c267201](https://github.com/HuynhHHuy/zip-fingerprinting/commit/c267201).
- **Bản sửa:** [9abfaa5](https://github.com/HuynhHHuy/zip-fingerprinting/commit/9abfaa5).
- **Phụ lục A và Sửa đổi 1:** [55ebf91](https://github.com/HuynhHHuy/zip-fingerprinting/commit/55ebf91).
- **Cây `heldout3` và lệnh sinh mẫu:**
  [816ce9a](https://github.com/HuynhHHuy/zip-fingerprinting/commit/816ce9a). mtime của cây là
  `12:00:00.1234567`, không tròn giây và không tròn mili-giây.
- **Sửa đổi 2** (cột của bảng nhầm lẫn cho nhãn chỉ có ở profile tự đo, chỉ sửa báo cáo):
  [e295484](https://github.com/HuynhHHuy/zip-fingerprinting/commit/e295484), trước lần chạy đánh giá.

### 1.1 Tập kiểm tra

Hash bundle được [công bố trên #78](https://github.com/HuynhHHuy/zip-fingerprinting/issues/78#issuecomment-7763605398)
**trước khi đánh giá**:
- `metadata.json` `ec3c0f6f…8de1`;
- `SHA256SUMS.txt` `3f39dfb8…4514`.

| Môi trường | Công cụ (phiên bản) | Mẫu |
| --- | --- | --- |
| Host Windows 11 (10.0.26300), CLI | 7-Zip 26.04, WinRAR 6.23, Bandizip 7.47, Compressed folder (`CopyHere`), PowerShell 5.1 và 7.6 | 11 |
| Host Windows 11, GUI | WinZip 29.0 (29.0.16416), cùng binary với vòng 2 | 2 |
| VM Windows 10 v2004 (10.0.19041) | 7-Zip 19.00, WinRAR 5.91, Bandizip 6.29 (`bc.exe`), Compressed folder (`CopyHere`), PowerShell 5.1 | 10 |

30 mục trong catalogue:
- **23 mẫu sinh được** và đều được chấm, không trùng SHA-256;
- **1 mẫu lỗi:** Bandizip 7.47 `folder` trên host. Generator dừng vì danh sách thư mục của archive
  có `archive/` ngoài dự kiến, và không thử lại;
- **6 mẫu bỏ qua:** WinZip trong hai lần chạy bằng script (WinZip làm bằng tay), PowerShell 7 trên
  VM (không cài).

**Sự cố WinZip.** Ở mẫu `contents`, ba lần bấm **Add to heldout3.zip** lúc 13:44–13:45 làm
`winzip64.exe` sập (`0xc0000005` trong `windows.storage.dll` và `shcore.dll`, Application log sự
kiện 1000). Không lần nào ghi ra tệp. Lần thứ tư lúc 14:30, cùng menu, thành công. Metadata của mẫu
ghi lại việc này.

### 1.2 Cách chạy

Mỗi cấu hình chạy **một lần**, với
`experiments/evaluate_classifier.py --predictor cli [--observed-profiles]`, như vòng 2:
- **C1 và C3:** từ `e295484`.
- **C2 và C4:** từ một worktree tại `39fffa7` (`main` trước bản sửa), chép vào **cùng file evaluator**
  của `e295484`. Như vậy chỉ `classifier.py`, `rules.py` và `extractor.py` khác nhau giữa hai cài
  đặt. Hash của ba file này có trong từng báo cáo.

## 2. Giả thuyết

| | Giả thuyết | Kết quả |
| --- | --- | --- |
| H1 | Với bản sửa, mẫu WinRAR và WinZip không còn bị trừ ở `unicode_extra_field_variant` | **đúng.** C2 trừ ứng viên WinRAR/WinZip ở mọi mẫu 7-Zip, WinRAR và WinZip; C1 không trừ ở mẫu nào. |
| H2 | WinZip cho `fff0000`, còn 7-Zip, WinRAR và Bandizip cho `fffffff` | **đúng ở mọi mẫu đo được.** Bandizip 6.29 không ghi `0x000A` nên không có mẫu nano giây. |
| H3 | Catalog bài báo có bản sửa nhận đúng WinZip nhiều hơn cài đặt cũ | **đúng:** 2/2 so với 0/2. |
| H4 | WinRAR vẫn có thể bị gán thành 7-Zip | **đúng:** 4/4 mẫu WinRAR thành 7-Zip ở cả C1 và C2. |
| H5 | Nano giây tách 7-Zip khỏi WinZip, bản sửa không làm mẫu 7-Zip thành `AMBIGUOUS` | **đúng:** 7-Zip 4/4 đúng ở C1. |

## 3. Chi tiết theo công cụ, catalog bài báo

| Công cụ | Mẫu | C2 (cũ) | C1 (có bản sửa) |
| --- | --- | --- | --- |
| 7-Zip 26.04 / 19.00 | 4 | 4 đúng | 4 đúng |
| WinRAR 6.23 / 5.91 | 4 | 4 → 7-Zip | 4 → 7-Zip |
| WinZip 29.0 | 2 | 2 `AMBIGUOUS` | **2 đúng** |
| Bandizip 7.47 | 1 | 1 đúng | 1 đúng |
| Bandizip 6.29 | 2 | 2 `UNKNOWN` | 2 `UNKNOWN` |
| Compressed folder | 4 | 4 đúng | 4 đúng |
| PowerShell 5.1 / 7 (ngoài catalog bài báo) | 6 | 6 → Compressed folder | 6 → Compressed folder |

## 4. Giới hạn

- Tập nhỏ: 17 mẫu trong catalog bài báo, chỉ Windows. Phần chênh C1–C2 đến từ 2 mẫu WinZip của
  **một** bản WinZip.
- WinZip là thao tác GUI bằng tay, một lần cho mỗi biến thể; có ảnh chụp, không có ảnh hộp About.
- Mẫu nano giây `fff0000` được tính cho cả archive nếu **một** entry có phần lẻ tròn mili-giây. Trên
  cây này mọi tệp có cùng mtime nên không ảnh hưởng, nhưng với tệp thật thì tín hiệu này dễ cho kết
  quả sai. Phát hiện sau khi đã đăng ký; đã sửa sau đánh giá## 5. Cập nhật sau đánh giá (16/12/2026)

Các việc mà bản đầu của báo cáo ghi là "tiếp theo" đã xong. Không việc nào chạy lại đánh giá trên
`heldout3`, nên số liệu ở trên giữ nguyên.

- **#78 đã đóng** sau khi kết quả được
  [công bố](https://github.com/HuynhHHuy/zip-fingerprinting/issues/78#issuecomment-7763698512), như
  điểm dừng đã đăng ký.
- **EOCD giả, `app.xml` hỏng, ZIP64:** merge qua
  [#81](https://github.com/HuynhHHuy/zip-fingerprinting/pull/81). Đầu ra trên 137 mẫu phát triển
  không đổi.
- **Mẫu nano giây:** merge qua [#82](https://github.com/HuynhHHuy/zip-fingerprinting/pull/82). Giờ
  một mtime đủ độ chính xác 100 ns là đủ để gán `fffffff`; `fff0000` chỉ còn khi mọi phần lẻ đều tròn
  mili-giây. Chạy lại trên 137 mẫu phát triển: đầu ra không đổi. `heldout3` không bị ảnh hưởng vì
  mọi mtime ở đó đều là `.1234567`.

 kết quả.

Bằng chứng: [`evidence/heldout3-evaluation-2026-12-16.json`](evidence/heldout3-evaluation-2026-12-16.json).
