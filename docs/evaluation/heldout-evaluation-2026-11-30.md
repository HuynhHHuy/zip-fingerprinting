# Đánh giá trên tập kiểm tra độc lập — PH7-EVAL-002/A4 (30/11/2026)

**Kết quả: không đạt trên cả hai catalog.** Với catalog bài báo + profile tự đo, độ chính xác
công cụ Windows là 15/19 = 78,9 %, dưới ngưỡng 90 %. Độ chính xác OS là 29/35 = 82,9 %, dưới
ngưỡng 100 %. Độ phủ thì đủ. Theo điểm dừng của mục 5.4 trong
[đăng ký trước](../research/eval-002-heldout-preregistration.md), #22 giữ mở, và **không chỉnh
luật** dựa trên tập này.

Không mẫu nào bị đoán sai OS. Với catalog mở rộng, cũng không mẫu nào bị đoán sai công cụ: cả
4 lỗi là `UNKNOWN`, tức classifier không đưa ra ứng viên nào. Hai nhóm gây lỗi là "Send to"
bằng GUI trên Windows 11 và Bandizip 6.29 `bc.exe`. Mục 3 mô tả cả hai.

## 1. Quy trình

- **Tập kiểm tra:** sinh trong #44 ngày 30/11/2026, trên commit `9377f80`. Hash của bundle được
  công bố trên #44 [trước khi đánh giá](https://github.com/HuynhHHuy/zip-fingerprinting/issues/44#issuecomment-7273277521):
  `metadata.json` `779b3202…`, `SHA256SUMS.txt` `08b84061…`.
- **Evaluator:** `experiments/evaluate_classifier.py --predictor cli`, tức phân loại qua CLI
  `zip_fingerprint identify`. Chạy trên commit `388202f`, sau PR #57. PR #57 chỉ sửa cách gán
  nhãn thật cho run held-out, theo mục 5.2. Với tập phát triển, kết quả của evaluator giống hệt
  trước PR.
- **Số lần chạy:** mỗi catalog chạy **đúng một lần**, không có lần chạy lại.
  1. `--data-dir <bundle> --predictor cli` → `heldout-paper.json`
  2. như trên, thêm `--observed-profiles` → `heldout-observed.json`

  Cả hai lần đều thoát với mã 0.
- **`git_dirty: true`** trong hai báo cáo là do ba file chưa track của người vận hành (một slide,
  một ghi chú và một thư mục mẫu Case 2 đã bị git ignore). Không file nào trong số đó thuộc mã
  nguồn hay test.
- **Bằng chứng:** prerelease
  [`evidence-ph7-eval-002-heldout-2026-11-30`](https://github.com/HuynhHHuy/zip-fingerprinting/releases/tag/evidence-ph7-eval-002-heldout-2026-11-30)
  chứa bundle bản công bố, hai báo cáo JSON và `ASSETS-SHA256SUMS.txt`. Manifest nằm ở
  [evidence/heldout-evaluation-2026-11-30.json](evidence/heldout-evaluation-2026-11-30.json).

## 2. Tập kiểm tra

Catalogue có 45 bản ghi: 35 `generated`, 2 `failed` và 8 `skipped`. Cả 35 mẫu dùng được đều có
SHA-256 khác nhau, và không SHA-256 nào xuất hiện ở nhiều run. Vì vậy số liệu thô và số liệu
trên tập SHA-256 duy nhất trùng nhau.

| Môi trường | Công cụ (phiên bản) | Mẫu |
| --- | --- | --- |
| Windows 11 10.0.26200, host | 7-Zip 26.04, WinRAR 6.23, Bandizip 7.47.0.1, zipfldr (`CopyHere`), PowerShell 5.1 và 7.6 | 11 |
| Windows 11, host, GUI | WinZip 29.0 (2), "Send to → Compressed (zipped) folder" (2) | 4 |
| Windows 10 v2004 build 19041, VM | 7-Zip 19.00, WinRAR 5.91, Bandizip 6.29.0.1 (`bc.exe`), zipfldr, PowerShell 5.1 | 10 |
| Ubuntu 24.04.3, VM | Info-ZIP Zip 3.0, 7-Zip 23.01, GNOME Files 46.4 (GUI) | 6 |
| macOS 15.8.2 arm64, GitHub Actions `macos-15` | `zip`, `ditto` | 4 |

Trong 35 mẫu, 27 mẫu nằm trong catalog. 8 mẫu còn lại nằm ngoài: 6 mẫu PowerShell và 2 mẫu
`ditto`. Độ phủ đạt yêu cầu: năm công cụ của Bảng 6 đều có mẫu, và có mẫu Ubuntu lẫn macOS.
Bảng 7 còn ba nhãn không có mẫu: `macOS/Bandizip`, `macOS/Compress` và `macOS/WinZip`. Đăng
ký trước không yêu cầu ba nhãn này.

Các sự cố khi sinh mẫu được ghi trên #44:
- Bandizip 7.47 `folder` bị `failed` và không chạy lại.
- WinZip `contents` và GNOME Files `folder` phải làm lại do người thao tác nhầm thư mục.
- Phiên bản WinZip đọc từ registry.
- macOS chạy trên `macos-15`.

## 3. Kết quả

### 3.1 So với ngưỡng (mục 5.3)

| Chỉ số | Ngưỡng | Catalog bài báo (tái hiện) | Bài báo + tự đo (mở rộng) |
| --- | --- | --- | --- |
| Độ chính xác công cụ Windows, 5 công cụ Bảng 6 | ≥ 90 % | 8/19 = 42,1 %, `not_met` | 15/19 = 78,9 %, `not_met` |
| Độ chính xác OS | 100 % | 29/35 = 82,9 %, `not_met` | 29/35 = 82,9 %, `not_met` |
| Độ chính xác công cụ, mọi mẫu trong catalog | — | 16/27 | 23/27 |
| Candidate coverage | — | 23/27 | 23/27 |
| PowerShell (dòng riêng, không vào mẫu số) | — | 0/6, cả 6 bị gán thành `Windows/Compressed folder` | 6/6 |
| `ditto` (ngoài catalog) | — | 2/2 `UNKNOWN`, không bị gán nhầm | 2/2 `UNKNOWN` |

Mẫu số OS của evaluator gồm mọi mẫu có OS thật, kể cả mẫu ngoài catalog; định nghĩa này giữ
nguyên từ ngày 25/11. Nếu chỉ tính mẫu trong catalog thì OS đúng 23/27. Cả 4 mẫu không đạt
đều là `UNKNOWN`, không mẫu nào bị đoán sai OS. Theo từng OS: Ubuntu 6/6, Windows 21/25,
macOS 2/4 (2 mẫu không đạt là `ditto`).

> **Ghi chú (9/12/2026).** Bản đăng ký trước (mục 5.3) đặt ngưỡng OS trên mẫu trong catalog. Con số
> 29/35 ở trên dùng phạm vi rộng hơn của evaluator. Lỗi này được đính chính ở
> [báo cáo vòng 2, mục 5](heldout2-evaluation-2026-12-09.md#5-đính-chính-ngưỡng-os-tính-theo-định-nghĩa-đã-đăng-ký).
> Kết luận của vòng 1 không đổi, vì công cụ Windows chỉ đúng 15/19.

### 3.2 Ma trận nhầm lẫn (mẫu trong catalog)

| Nhãn thật | Catalog bài báo | Bài báo + tự đo |
| --- | --- | --- |
| Windows/7-Zip (4) | 4 đúng | 4 đúng |
| Windows/WinRAR (4) | 4 → `Windows/7-Zip` | 4 đúng |
| Windows/WinZip (2) | 2 → `Windows/7-Zip` | 2 đúng |
| Windows/Bandizip (3) | 1 AMBIGUOUS (Bandizip/WinZip), 2 UNKNOWN | 1 đúng, 2 UNKNOWN |
| Windows/Compressed folder (6) | 4 đúng, 2 UNKNOWN | 4 đúng, 2 UNKNOWN |
| Ubuntu/zip, 7-Zip, Compress (2+2+2) | 6 đúng | 6 đúng |
| macOS/zip (2) | 2 đúng | 2 đúng |

Kết quả theo phiên bản công cụ:
- WinRAR 6.23 trên host và 5.91 trên VM, cũng như 7-Zip 26.04 và 19.00, cho cùng kết quả.
- Với catalog mở rộng, WinRAR đúng ở cả hai phiên bản.
- `version_made_by` của WinRAR 5.91 khớp profile tự đo (31), là profile được đo trên bản 6.23.

### 3.3 Hai nhóm `UNKNOWN`

**"Send to → Compressed (zipped) folder" bằng GUI, Windows 11 26200 (2 mẫu).** Các mẫu này
mang:
- host OS = 3 (UNIX), `version_made_by` = 788;
- data descriptor;
- extra field `0x5455` và `0x7875` ở cả LFH lẫn CDH.

Không profile Windows nào có bố cục này. Host OS 3 chỉ dẫn tới profile macOS/Ubuntu, và cũng
không khớp profile nào trong đó.

Cùng cây nguồn, khi nén qua shell `CopyHere` (zipfldr) trên chính máy đó, vẫn ra bố cục
zipfldr cũ: host 0, không extra field, không data descriptor. Bố cục này được nhận diện đúng,
và trên VM Windows 10 cũng vậy.

Như vậy, trên build này, mục "Send to" của Explorer không còn cho cùng bố cục với zipfldr.
Mục 6 của đăng ký trước đã nêu rủi ro này. Nguyên nhân (engine nén mới của Windows 11) **chưa
xác minh**.

**Bandizip 6.29.0.1 `bc.exe`, VM Windows 10 (2 mẫu).** Cả LFH lẫn CDH chỉ có `0x7075`, không
có `0x000A`, trong khi Bảng 6 yêu cầu CDH có `0x000A`.

Bố cục này giống profile "Bandizip rewrite" của #35. Profile đó cố ý không có trong catalog
tạo mới (Sửa đổi 1, mục 2).

VM này dùng cấu hình Bandizip của Case 2 (#19): "Unicode names in extra field" bật, "NTFS
time" bật. Dù "NTFS time" bật, `bc.exe` vẫn không ghi `0x000A`. Chưa xác minh được đây là
hành vi của `bc.exe` hay của bản 6.29.

Bandizip 7.47 `contents` trên host có `0x000A` trong CDH và được nhận diện đúng với catalog mở
rộng.

### 3.4 Profile tự đo thay đổi gì

Profile tự đo (#43) giúp nhận diện đúng:
- WinRAR: 4/4 mẫu, trên cả hai phiên bản;
- WinZip: 2/2 mẫu;
- Bandizip 7.47: 1 mẫu;
- PowerShell: 6/6 mẫu, gồm PowerShell 5.1 với Archive 1.2.7 và 1.0.1.0, cùng PowerShell 7.6.

Profile tự đo không gây nhầm lẫn mới: với catalog mở rộng, không có mẫu nào `wrong` hay
`AMBIGUOUS`. Dù vậy, nó không đủ để đạt ngưỡng, vì hai bố cục ở mục 3.3 nằm ngoài mọi profile.

## 4. Quyết định cho #22 (mục 5.4)

**Không đạt, nên giữ #22 mở.** Con số tái hiện được công bố là 42,1 % (công cụ Windows) và
82,9 % (OS). Con số mở rộng là 78,9 % và 82,9 %.

Theo đăng ký trước, không được chỉnh luật dựa trên tập này. Hai hướng có thể đưa vào một
**đăng ký trước mới, kèm tập kiểm tra mới**:
- một profile cho bố cục "Send to" của Windows 11;
- một biến thể Bandizip không có `0x000A`.

Chưa hướng nào được triển khai.

## 5. Giới hạn

- Tập nhỏ (35 mẫu), không mù, không đại diện thống kê. Điểm heuristic không phải xác suất đã
  hiệu chuẩn.
- Mỗi cấu hình công cụ chỉ có hai biến thể, nên lỗi của một công cụ thường xuất hiện theo cặp.
- Host và VM Windows 10 khác phiên bản công cụ, nhưng không phải bằng chứng hoàn toàn độc lập.
  Runner macOS là môi trường CI.
- Bản công bố bỏ ảnh chụp các lần chạy GUI, và thay đường dẫn cá nhân và tên máy bằng
  `<user>`, `<vm-host>`. `REDACTIONS.json` ghi hash trước và sau của từng file bị đổi. ZIP mẫu
  giống hệt bundle gốc.
