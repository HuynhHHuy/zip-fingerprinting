# Đánh giá trên tập kiểm tra vòng 2 — #22 / #74 (9/12/2026)

## Kết quả

**Không đạt cả hai ngưỡng, nên #22 giữ mở** (điểm dừng mục 5 của
[đăng ký trước vòng 2](../research/eval-002-round2-preregistration.md)).

Với catalog bài báo + profile tự đo vòng 2:

| Chỉ số | Kết quả | Ngưỡng | Trạng thái |
| --- | --- | --- | --- |
| Công cụ Windows | 19/19 = 100 % | ≥ 90 % | **đạt** |
| OS | 33/35 = 94,3 % | 100 % | **không đạt** |

Độ phủ đủ. Hai mẫu làm hỏng ngưỡng OS là `ditto` trên macOS. Đây là công cụ ngoài catalog:
classifier không trả ứng viên nào nên trả về `UNKNOWN`. Mẫu số OS gồm cả mẫu ngoài catalog. Định
nghĩa này giữ nguyên từ vòng 1, và vòng 1 cũng đã tính đúng hai mẫu `ditto` này.

**Với mẫu trong catalog:**
- **Catalog vòng 2:** 27/27 đúng. Không có `wrong`, `AMBIGUOUS` hay `UNKNOWN`.
- **Hai profile mới:**
  - P1 ("Send to", Windows 11) nhận đúng 2/2 mẫu trên **10.0.26300**, dù được đo trên 26200.
  - P2 (Bandizip 6.29 `bc.exe`) nhận đúng 2/2.
- **Catalog vòng 1 (để so sánh):** cả 4 mẫu trên là `UNKNOWN`.

Lần chạy evaluator đầu tiên gán sai **nhãn đúng** cho run `heldout2`. Lỗi được sửa thành Sửa
đổi 2 (mục 1.3). Dự đoán của classifier ở cả 44 mẫu không đổi.

## 1. Quy trình

### 1.1 Đăng ký trước và triển khai

- **Đăng ký trước:** [eeb41a8](https://github.com/HuynhHHuy/zip-fingerprinting/commit/eeb41a8),
  có trước mọi code và mẫu của vòng 2.
- **Sửa đổi 1** (lọc ứng viên theo host byte của luật):
  [12cdcad](https://github.com/HuynhHHuy/zip-fingerprinting/commit/12cdcad), có trước code triển
  khai.
- **Triển khai P1/P2:** [8770d8e](https://github.com/HuynhHHuy/zip-fingerprinting/commit/8770d8e).
- **Kiểm tra trên tập phát triển** (phụ lục A):
  [b97cba3](https://github.com/HuynhHHuy/zip-fingerprinting/commit/b97cba3).
- **Cây `heldout2` và lệnh sinh mẫu:**
  [963390a](https://github.com/HuynhHHuy/zip-fingerprinting/commit/963390a). Mọi mẫu kiểm tra được
  sinh từ commit này.

### 1.2 Tập kiểm tra

Hash bundle được [công bố trên #22](https://github.com/HuynhHHuy/zip-fingerprinting/issues/22#issuecomment-7538447975)
**trước khi đánh giá**:
- `metadata.json` `55bf76c8…c326`;
- `SHA256SUMS.txt` `ecd5e57c…ee40`.

| Môi trường | Công cụ (phiên bản) | Mẫu |
| --- | --- | --- |
| Windows 11 10.0.26300, host | 7-Zip 26.04, WinRAR 6.23, Bandizip 7.47.0.1, zipfldr (`CopyHere`), PowerShell 5.1 và 7.6 | 11 (+1 `failed`) |
| Windows 11 10.0.26300, host, GUI | WinZip 29.0 (2), "Send to → Compressed (zipped) folder" (2) | 4 |
| Windows 10 v2004 build 19041, VM | 7-Zip 19.00, WinRAR 5.91, Bandizip 6.29.0.1 (`bc.exe`), zipfldr, PowerShell 5.1 | 10 |
| Ubuntu 24.04.3, VM | Info-ZIP Zip 3.0, 7-Zip 23.01, GNOME Files 46.4 (GUI) | 6 |
| macOS 15.8.2 arm64, GitHub Actions `macos-15` ([run](https://github.com/HuynhHHuy/zip-fingerprinting/actions/runs/48180887942)) | `zip`, `ditto` | 4 |

Catalogue có 44 bản ghi: 35 `generated`, 1 `failed` và 8 `skipped`. Cả 35 mẫu có SHA-256 khác
nhau. 27 mẫu nằm trong catalog; 8 mẫu ngoài catalog là 6 PowerShell và 2 `ditto`. Năm công cụ của
Bảng 6, Ubuntu và macOS đều có mẫu.

Sự cố khi sinh mẫu:
- Bandizip 7.47 `folder` trên host bị `failed` vì bỏ thư mục gốc. Đây đúng là hành vi đã ghi ở vòng
  1, nên không chạy lại.
- Không mẫu GUI nào phải làm lại.
- Phiên bản WinZip đọc từ registry và file exe, vì không có ảnh hộp thoại About.

VM được điều khiển bằng script trên đĩa `HELDOUT2` (SHA-256 `6f6b8f7d…65a1`), do người vận hành
chạy bên trong máy khách. Máy chính không đăng nhập vào VM. Log và môi trường của từng máy nằm
trong `environments/` của bundle.

### 1.3 Chạy evaluator và Sửa đổi 2

- **Lệnh:** `experiments/evaluate_classifier.py --data-dir <bundle> --predictor cli`, thêm
  `--observed-profiles` cho catalog mở rộng.
- **Catalog vòng 1:** chạy từ `main` (`ba9080a`), predictor `api`. Lý do: predictor `cli` gọi
  package đã cài, mà package đó trỏ vào code của nhánh.

**Lần chạy đầu** báo `insufficient_coverage`, vì WinZip, Compressed folder và mọi mẫu Ubuntu bị
xếp "ngoài catalog". Nguyên nhân là `ground_truth` chỉ dùng cách gán nhãn của tập held-out khi
`set == "heldout"`, nên run `heldout2` rơi về cách gán nhãn của tập phát triển cũ.

Lỗi được sửa và ghi thành **Sửa đổi 2**
([789cea7](https://github.com/HuynhHHuy/zip-fingerprinting/commit/789cea7), phụ lục B của bản
đăng ký) trước khi chấm lại. Mỗi catalog được chấm lại đúng một lần.

**Kiểm tra sau khi chấm lại:** ở cả 3 catalog và cả 44 mẫu, `candidates` giống hệt lần chạy đầu.
Chỉ có nhãn đúng và số đếm thay đổi. Ba báo cáo của lần chạy đầu được công bố cùng prerelease, với
tiền tố `run1-invalid-`.

Không có luật, profile, ngưỡng hay mẫu nào được chỉnh sau khi thấy kết quả.

`git_dirty: true` trong các báo cáo có hai lý do:
- ba file chưa track của người vận hành (không thuộc mã nguồn hay test);
- với catalog vòng 1, bản evaluator đã sửa được chép vào worktree của `main`.

### 1.4 Bằng chứng

Prerelease
[`evidence-ph7-eval-002-round2-2026-12-09`](https://github.com/HuynhHHuy/zip-fingerprinting/releases/tag/evidence-ph7-eval-002-round2-2026-12-09)
chứa:
- bundle bản công bố;
- 3 báo cáo JSON, cộng 3 báo cáo của lần chạy đầu;
- `ASSETS-SHA256SUMS.txt`.

Manifest nằm ở
[evidence/heldout2-evaluation-2026-12-09.json](evidence/heldout2-evaluation-2026-12-09.json).

## 2. Kết quả

### 2.1 So với ngưỡng

| Chỉ số | Ngưỡng | Bài báo (tái hiện) | Bài báo + tự đo vòng 2 | Catalog vòng 1 (so sánh) |
| --- | --- | --- | --- | --- |
| Công cụ Windows, 5 công cụ Bảng 6 | ≥ 90 % | 9/19 = 47,4 %, `not_met` | **19/19 = 100 %, `met`** | 15/19 = 78,9 % |
| OS | 100 % | 29/35 = 82,9 %, `not_met` | **33/35 = 94,3 %, `not_met`** | 29/35 = 82,9 % |
| Công cụ, mọi mẫu trong catalog | — | 17/27 | 27/27 | 23/27 |
| `ditto` (ngoài catalog) | — | 2/2 `UNKNOWN` | 2/2 `UNKNOWN` | 2/2 `UNKNOWN` |
| PowerShell (ngoài catalog bài báo) | — | 6/6 bị gán thành `Windows/Compressed folder` | 6/6 đúng nhãn tự đo | 6/6 đúng nhãn tự đo |

OS đúng theo từng OS, với catalog vòng 2:
- Windows 25/25;
- Ubuntu 6/6;
- macOS 2/4 (2 mẫu không đạt là `ditto`).

Không mẫu nào bị đoán sai OS: mọi lỗi OS đều là `UNKNOWN`.

### 2.2 Ma trận nhầm lẫn (mẫu trong catalog)

| Nhãn thật | Bài báo | Bài báo + tự đo vòng 2 | Catalog vòng 1 |
| --- | --- | --- | --- |
| Windows/7-Zip (4) | 4 đúng | 4 đúng | 4 đúng |
| Windows/WinRAR (4) | 4 → `Windows/7-Zip` | 4 đúng | 4 đúng |
| Windows/WinZip (2) | 2 → `Windows/7-Zip` | 2 đúng | 2 đúng |
| Windows/Bandizip (3) | 1 đúng, 2 UNKNOWN | 3 đúng | 1 đúng, 2 UNKNOWN |
| Windows/Compressed folder (6) | 4 đúng, 2 UNKNOWN | 6 đúng | 4 đúng, 2 UNKNOWN |
| Ubuntu/zip, 7-Zip, Compress (2+2+2) | 6 đúng | 6 đúng | 6 đúng |
| macOS/zip (2) | 2 đúng | 2 đúng | 2 đúng |

### 2.3 Hai profile mới trên tập mới

- **P1, "Send to → Compressed (zipped) folder"** (Windows 11 10.0.26300, GUI, 2 mẫu): cả hai khớp
  duy nhất (HIGH, 1.0).
  - Bố cục không đổi giữa 26200 và 26300.
  - Mẫu `CopyHere` trên cùng host vẫn ra bố cục zipfldr cũ và được nhận đúng qua Algorithm 3 (0,99).
- **P2, Bandizip 6.29 `bc.exe`** (VM Windows 10, 2 mẫu): cả hai khớp duy nhất (HIGH, 1.0).
  - Lần này biến thể `folder` có mặt, khác vòng 1.
  - Bandizip 7.47 `contents` trên host vẫn khớp profile Bandizip vòng 1 qua Algorithm 3 (0,88).

Với cả 3 catalog, không có mẫu nào `wrong` hay `AMBIGUOUS`. Hai profile mới không gây nhầm lẫn với
nhãn khác.

## 3. Quyết định cho #22

**Không đạt, nên giữ #22 mở.**
- Con số tái hiện của catalog bài báo: 47,4 % (công cụ Windows) và 82,9 % (OS).
- Con số mở rộng: 100 % và 94,3 %.

Ngưỡng OS 100 % đang tính cả mẫu của công cụ ngoài catalog. Một classifier chỉ dùng profile, như
ở đây, không thể đạt ngưỡng này nếu tập kiểm tra có một công cụ không có profile, như `ditto`. Đây
là câu hỏi về **định nghĩa ngưỡng**, để người hướng dẫn quyết định. Báo cáo này không đổi định
nghĩa sau khi đã thấy kết quả.

Các hướng cho bước tiếp theo, hướng nào cũng cần một đăng ký trước mới:
- tách ngưỡng OS thành "trong catalog" và "ngoài catalog";
- hoặc thêm một profile `ditto` rồi đo trên một tập mới.

## 4. Giới hạn

- **Tập nhỏ.** Tập có 35 mẫu, không mù, không đại diện thống kê. Điểm heuristic không phải xác
  suất đã hiệu chuẩn.
- **Lỗi theo cặp.** Mỗi cấu hình công cụ chỉ có hai biến thể, nên lỗi của một công cụ thường xuất
  hiện theo cặp.
- **P1 chưa được đo rộng.** P1 mới được đo trên hai bản Windows 11 (26200 và 26300) của một máy.
  P2 mới được đo trên một VM với cấu hình Bandizip của Case 2 (#19).
- **Môi trường không độc lập hoàn toàn.** Host và VM không phải bằng chứng hoàn toàn độc lập. Runner
  macOS là môi trường CI.
- **Thứ tự chạy.** Sửa đổi 2 được làm **sau** lần chạy đầu. Dự đoán không đổi, nhưng thứ tự này lệch
  khỏi quy tắc "chạy một lần" và được ghi lại ở đây.
- **Bản công bố.** Bản công bố bỏ 6 ảnh chụp GUI và thay đường dẫn cá nhân, tên tài khoản, tên máy
  bằng `<user>` và `<vm-host>`. `REDACTIONS.json` ghi hash trước và sau của từng file bị đổi.
  36/36 ZIP mẫu giống hệt bundle gốc.
