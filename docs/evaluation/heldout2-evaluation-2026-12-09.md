# Đánh giá trên tập kiểm tra vòng 2 — #22 / #74 (9/12/2026)

## Kết quả

> **Đính chính (9/12/2026, [mục 5](#5-đính-chính-ngưỡng-os-tính-theo-định-nghĩa-đã-đăng-ký)).**
> Bản đầu của báo cáo kết luận "không đạt" vì chấm ngưỡng OS trên mọi mẫu, kể cả công cụ ngoài
> catalog. Cả hai bản đăng ký trước đặt ngưỡng OS trên **mẫu trong catalog**. Chấm lại theo đúng
> định nghĩa đó, catalog vòng 2 **đạt cả hai ngưỡng**. Dự đoán không đổi ở cả 44 mẫu.

**Đạt cả hai ngưỡng và đủ độ phủ.** Theo điểm dừng mục 5 của
[đăng ký trước vòng 2](../research/eval-002-round2-preregistration.md), báo cáo này **đề xuất đóng
#22**, ghi rõ ngưỡng đạt nhờ profile tự đo của vòng 1 và vòng 2.

Với catalog bài báo + profile tự đo vòng 2:

| Chỉ số | Kết quả | Ngưỡng | Trạng thái |
| --- | --- | --- | --- |
| Công cụ Windows | 19/19 = 100 % | ≥ 90 % | **đạt** |
| OS, mẫu trong catalog | 33/33 = 100 % | 100 % | **đạt** |

Hai mẫu `ditto` trên macOS là công cụ ngoài catalog. Classifier không trả ứng viên nào nên trả về
`UNKNOWN`, không đoán sai OS. Theo bản đăng ký, hai mẫu này được báo riêng và không thuộc ngưỡng.
Nếu tính cả chúng thì OS là 33/35; con số này chỉ để tham khảo.

Catalog bài báo (con số tái hiện) vẫn không đạt: công cụ Windows 9/19, OS 23/27.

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
| OS, mẫu trong catalog (ngưỡng) | 100 % | 23/27 = 85,2 %, `not_met` | **33/33 = 100 %, `met`** | 29/33 = 87,9 % |
| OS, mọi mẫu (tham khảo, không phải ngưỡng) | — | 29/35 | 33/35 | 29/35 |
| Công cụ, mọi mẫu trong catalog | — | 17/27 | 27/27 | 23/27 |
| `ditto` (ngoài catalog) | — | 2/2 `UNKNOWN` | 2/2 `UNKNOWN` | 2/2 `UNKNOWN` |
| PowerShell (ngoài catalog bài báo) | — | 6/6 bị gán thành `Windows/Compressed folder` | 6/6 đúng nhãn tự đo | 6/6 đúng nhãn tự đo |

"Trong catalog" theo mục 5.2 của bản đăng ký vòng 1:
- với catalog bài báo là 27 mẫu, không có PowerShell;
- với hai catalog có profile tự đo là 33 mẫu, có 6 mẫu PowerShell.

`ditto` luôn ngoài catalog.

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

**Đạt cả hai ngưỡng (đã đính chính), nên đề xuất đóng #22.** Quyết định đóng thuộc về người
hướng dẫn.
- **Con số mở rộng** (bài báo + tự đo vòng 2): công cụ Windows 100 %, OS trong catalog 100 %.
  Ngưỡng đạt **nhờ profile tự đo**: 6 profile của vòng 1 và P1, P2 của vòng 2.
- **Con số tái hiện** (chỉ catalog bài báo): công cụ Windows 47,4 %, OS trong catalog 85,2 %. Đây
  vẫn là kết quả âm của việc tái hiện bài báo.
- **Ngoài catalog:** `ditto` cho `UNKNOWN`, tức classifier từ chối thay vì đoán sai.

Bản đầu của mục này ghi "không đạt" và đề xuất tách ngưỡng OS. Đề xuất đó dựa trên định nghĩa sai.
Bản đăng ký đã tách ngưỡng như vậy ngay từ đầu (mục 5).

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
- **Chấm lại sau đính chính.** Evaluator được chạy lại sau khi sửa phạm vi ngưỡng OS. Đây là lần
  chạy thứ ba trên tập này. Dự đoán không đổi, nhưng đây vẫn là một lệch khỏi quy tắc "chạy một
  lần", được ghi lại ở mục 5.
- **Bản công bố.** Bản công bố bỏ 6 ảnh chụp GUI và thay đường dẫn cá nhân, tên tài khoản, tên máy
  bằng `<user>` và `<vm-host>`. `REDACTIONS.json` ghi hash trước và sau của từng file bị đổi.
  36/36 ZIP mẫu giống hệt bundle gốc.

## 5. Đính chính: ngưỡng OS tính theo định nghĩa đã đăng ký

**Lỗi.** Cả hai bản đăng ký trước đặt ngưỡng OS là 100 % trên **mẫu trong catalog**:
- [vòng 1, mục 5.3](../research/eval-002-heldout-preregistration.md), ngày 28/11;
- [vòng 2, mục 5](../research/eval-002-round2-preregistration.md), ngày 08/12.

Evaluator được viết ngày 20/11, trước cả hai bản, và tính ngưỡng OS trên mọi mẫu có OS thật, kể cả
công cụ ngoài catalog. Code chưa bao giờ được chỉnh theo bản đăng ký. Bản đầu của báo cáo này lấy
thẳng con số đó, và viết sai rằng định nghĩa "giữ nguyên từ vòng 1".

**Sửa.** Commit [7afcf66](https://github.com/HuynhHHuy/zip-fingerprinting/commit/7afcf66), theo
TDD:
- Ngưỡng OS dùng `os_accuracy_in_catalog`. Phạm vi là nhãn của catalog bài báo; với
  `--observed-profiles` thì thêm các nhãn chỉ có trong profile tự đo.
- `os_accuracy` trên mọi mẫu vẫn được giữ trong `metrics.*.os` để tham khảo.
- Test cũ `test_thresholds_not_met_are_reported` khẳng định ngưỡng OS 4/6 theo định nghĩa sai. Test
  này được sửa thành 3/5.

**Chấm lại.** Mỗi catalog chạy lại evaluator một lần, cùng lệnh như mục 1.3. Ở cả 3 catalog và cả
44 mẫu, `candidates`, dự đoán, nhãn đúng và kết quả OS giống hệt lần chạy trước. Chỉ ngưỡng thay
đổi:

| Catalog | OS (bản đầu) | OS, mẫu trong catalog (đính chính) |
| --- | --- | --- |
| Bài báo | 29/35, `not_met` | 23/27, `not_met` |
| Bài báo + tự đo vòng 2 | 33/35, `not_met` | **33/33, `met`** |
| Catalog vòng 1 | 29/35 | 29/33 |

Ba báo cáo đính chính nằm trong prerelease
[`evidence-ph7-eval-002-round2-erratum-2026-12-09`](https://github.com/HuynhHHuy/zip-fingerprinting/releases/tag/evidence-ph7-eval-002-round2-erratum-2026-12-09),
với tiền tố `erratum-`. Prerelease vòng 2 ban đầu được giữ nguyên.

**Vòng 1 không đổi kết luận.** Catalog tự đo vòng 1 chỉ đúng 15/19 công cụ Windows, nên vẫn không
đạt dù ngưỡng OS tính theo cách nào.
