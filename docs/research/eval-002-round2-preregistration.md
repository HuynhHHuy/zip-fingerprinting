# Đăng ký trước, vòng 2: hai profile Windows mới và tập kiểm tra mới (#22)

**Ngày đăng ký:** 08/12/2026. **Trạng thái:** đăng ký trước. Commit này có trước code của hai
profile mới và trước mẫu đầu tiên của tập kiểm tra vòng 2. Mọi thay đổi sau đó phải được commit
thành sửa đổi có ghi lý do. Sau khi tập kiểm tra có mẫu đầu tiên thì mục 2, 3 và 5 không được
đổi nữa.

Tài liệu này kế thừa [đăng ký trước vòng 1](eval-002-heldout-preregistration.md), gồm cả Sửa đổi
1 và 2. Điều gì không nói lại ở đây thì giữ như vòng 1.

## 1. Vì sao có vòng 2

Trên tập kiểm tra vòng 1 (#44, #45), catalog bài báo + tự đo không đạt ngưỡng:
- công cụ Windows đúng 15/19 = 78,9 % (ngưỡng ≥ 90 %);
- OS đúng 23/27 trên mẫu trong catalog (ngưỡng 100 %).

Cả 4 lỗi đều là `UNKNOWN`, đến từ hai bố cục mà không profile nào có
([báo cáo #45, mục 3.3](../evaluation/heldout-evaluation-2026-11-30.md#33-hai-nhóm-unknown)).
Vì hai bố cục này được tìm ra trên tập kiểm tra vòng 1, toàn bộ mẫu vòng 1 trở thành **tập phát
triển** của vòng 2. Con số nghiệm thu chỉ lấy từ một tập kiểm tra mới, sinh sau commit này.

## 2. Tập phát triển

| Tập | Mẫu |
| --- | --- |
| Vòng 1, tập kiểm tra (#44) | 35 mẫu, bundle `evidence-ph7-eval-002-heldout-2026-11-30` |
| Vòng 1, tập phát triển (tự sinh 25/11 và mẫu tác giả) | như mục 2 của đăng ký trước vòng 1 |

Giá trị header của hai bố cục, đo trên tập kiểm tra vòng 1 (mọi entry của mỗi archive cho cùng
giá trị, trừ những chỗ ghi rõ):

| Trường | "Send to → Compressed (zipped) folder", Windows 11 10.0.26200 (2 mẫu) | GNOME Files 46.4, Ubuntu (2 mẫu, để so) | Bandizip 6.29.0.1 `bc.exe`, Windows 10 (2 mẫu) | zipfldr `CopyHere` (4 mẫu, để so) |
| --- | --- | --- | --- | --- |
| Host OS, `version_made_by` | 3, 788 | 3, 788 | 0, 20 | 0, 20 |
| Data descriptor | có, ở entry deflate | có, ở entry deflate | không | không |
| Extra field LFH | `0x7875`, `0x5455` | `0x5455`, `0x7875` | không; `0x7075` với tên không phải ASCII | không |
| Extra field CDH, theo thứ tự | `0x7875`, `0x5455` | `0x5455`, `0x7875` | như LFH | không |
| Độ dài `0x5455` (LFH / CDH) | 13 / **5** | 13 / 13 | — | — |
| uid/gid trong `0x7875` | **0 / 0** | 1000 / 1000 | — | — |
| Quyền Unix trong external attributes | 0777 / 0666 | 0755 / 0644 | — | — |
| Entry thư mục gốc (biến thể `folder`) | có | có | có | không |
| ZIP lồng `inner.zip` | nén lại (method 8) | nén lại | nén lại | lưu nguyên (method 0) |

Nhận xét:
- Send to trên Windows 11 khác GNOME Files ở ba tiêu chí classifier đã đọc: thứ tự extra field
  CDH, độ dài `0x5455` ở CDH, và uid/gid. Quyền Unix cũng khác, nhưng classifier chưa đọc trường
  này và vòng 2 không thêm.
- Bandizip 6.29 giống Bandizip 7.47, chỉ thiếu `0x000A`. Với tên file chỉ có ASCII, bố cục này
  gần trùng zipfldr. Khi đó chỉ còn thư mục gốc và việc nén lại ZIP lồng để phân biệt (mục 6).
- Nguyên nhân của bố cục Send to (engine nén mới của Windows 11) **chưa được xác minh**. Profile
  chỉ dựa trên header đo được.

## 3. Hai profile mới được chốt

Hai profile được **thêm vào** catalog bài báo + tự đo, đặt cạnh profile cũ cùng nhãn. Chúng
không thay profile nào. `rules.py` (Bảng 6/7) và sáu profile của vòng 1 không đổi.

| Trường | P1: Compressed folder (Windows 11, "Send to") | P2: Bandizip (6.29, không `0x000A`) |
| --- | --- | --- |
| Nhãn | `Windows/Compressed folder` | `Windows/Bandizip` |
| `host_os_code` | 3 | 0 |
| `data_descriptor_required` | True | False |
| `local_extra_ids` / `central_extra_ids` | (`0x7875`, `0x5455`) / (`0x7875`, `0x5455`) | () / () |
| `local_extra_ids_unicode` / `central_extra_ids_unicode` | không đặt | (`0x7075`) / (`0x7075`) |
| `central_extra_sequence` | (`0x7875`, `0x5455`) | (`0x7075`) |
| `extra_5455_length_local` / `_central` | 13 / 5 | — |
| `default_uid_gid` | (0, 0) | — |
| `nanosecond_pattern` | — | — (không có `0x000A`) |
| `unicode_normalization` | — | NFC |
| `double_zipping_behavior` | True | True |
| `root_folder_header_exists` | — (biến thể `contents` không có thư mục gốc) | True |
| `version_made_by` | 788 | 20 |
| `directory_extract_version` | 20 | 20 |
| `deflate_option_flags` | 0 | 0 |
| `file_external_attributes_zero` | False | False |

Mỗi profile ghi nguồn là các run vòng 1 nó được đo từ (`run-b5b3g5vc`, `run-o_3kdl79` cho P1;
`run-6o6mv6dp` cho P2).

### 3.1 Hai profile cùng nhãn

Một nhãn giờ có thể có hai profile. Ở mọi nơi tính top-1 (evaluator và CLI), các ứng viên có cùng
nhãn được gộp lại, giữ điểm cao nhất. Hai profile cùng nhãn đồng điểm **không** được tính là
AMBIGUOUS. Đồng hạng giữa hai nhãn khác nhau vẫn là AMBIGUOUS như cũ.

### 3.2 Điều kiện trước khi sinh mẫu kiểm tra

- Không bật `--observed-profiles` thì kết quả phải giống hệt `main` trên mọi tập phát triển.
- Trên tập phát triển, catalog mới phải nhận đúng 4 mẫu `UNKNOWN` của #45 và không tạo lỗi mới
  (`wrong` hoặc `AMBIGUOUS`) ở mẫu nào khác. Kết quả kiểm này được ghi thành phụ lục trước khi
  sinh mẫu kiểm tra đầu tiên.
- Nếu một định nghĩa ở mục 3 bị đọc nhầm khi triển khai, được sửa **trước** mẫu kiểm tra đầu
  tiên, kèm lý do.

### 3.3 Sửa đổi 1 (trước mẫu kiểm tra đầu tiên): lọc theo host byte

Khi triển khai, mình thấy Algorithm 2 lọc ứng viên theo tên OS: host 0 chỉ giữ luật `Windows`,
host 3 chỉ giữ luật `macOS`/`Ubuntu`. P1 là luật `Windows` nhưng có host byte 3, nên **bị loại
trước khi được chấm**. Nếu giữ nguyên, P1 không bao giờ khớp và mục 3 không được thực hiện như đã
đăng ký.

Sửa: ứng viên của Algorithm 1 được giữ khi host byte của archive bằng `host_os_code` của chính
luật. Host byte không đọc được hoặc không nhất quán vẫn trả về rỗng như cũ. Mọi luật đã có
(bài báo và vòng 1) đều có `host_os_code` khớp với OS của nó (Windows ↔ 0, macOS/Ubuntu ↔ 3), nên
với các catalog cũ, kết quả không đổi. Điều này được kiểm ở mục 3.2.

Mục 3.1 được làm ở cả bộ phân loại, không chỉ ở evaluator:
- nếu mọi ứng viên của Algorithm 1 cùng một nhãn thì kết quả là HIGH như khi chỉ có một luật;
- trong Algorithm 3, chỉ giữ ứng viên điểm cao nhất của mỗi nhãn.

Với catalog bài báo và catalog vòng 1, mỗi nhãn chỉ có một luật, nên hai điểm này không đổi gì.

## 4. Tập kiểm tra vòng 2

### 4.1 Cây nguồn

Cây mới `heldout2`, sinh xác định bằng `scripts/prepare_heldout.py`. Cấu trúc tương đương vòng 1
nhưng mọi tên file và nội dung đều khác:

```text
heldout2/
├── notes-2027.txt             (ASCII, khoảng 5 KB văn bản)
├── media/
│   ├── values.tsv             (ASCII)
│   ├── chart.png              (khoảng 20 KB, seed khác vòng 1)
│   └── blank/                 (thư mục rỗng)
├── nested/bundle.zip          (ZIP lồng, zipfile của Python, method 8)
├── bảng-tóm-tắt.txt           (NFC)
└── 보고서.txt                  (NFC)
```

Compressed folder dùng bản chỉ có tên ASCII của cây này, như Sửa đổi 2.2 của vòng 1.

### 4.2 Ma trận

Giữ nguyên ma trận mục 4.2 của vòng 1, cùng máy và cùng phiên bản công cụ nếu còn:
- **Host Windows 11:** 7-Zip, WinRAR, Bandizip 7.47, WinZip (GUI), Compressed folder (shell
  `CopyHere` và GUI "Send to"), PowerShell 5.1 và 7;
- **VM Windows 10 v2004:** 7-Zip 19.00, WinRAR 5.91, Bandizip 6.29 (`bc.exe`), Compressed folder
  (`CopyHere`), PowerShell 5.1;
- **VM Ubuntu:** `zip`, `7z`, GNOME Files (GUI);
- **macOS** (GitHub Actions): `zip`, `ditto` (ngoài catalog).

Mỗi công cụ chạy hai biến thể `folder` và `contents`. Phiên bản thực tế được ghi lại; nếu khác
vòng 1 thì ghi rõ, không đổi công cụ.

Host đã được Windows Update từ 10.0.26200 (vòng 1) lên **10.0.26300**. Đây là phép thử thật cho
P1: nếu bố cục Send to đổi theo bản Windows thì kết quả sẽ cho thấy.

### 4.3 Quy tắc chạy

Như mục 4.3 của vòng 1. Ngoài ra:
- không chạy classifier trên mẫu kiểm tra trước bước đánh giá;
- trước khi đánh giá, SHA-256 của `metadata.json` và `SHA256SUMS.txt` của bundle được đăng trên
  #22.

## 5. Chỉ số, ngưỡng và điểm dừng

Giữ nguyên mục 5 của vòng 1: cách đếm, ngưỡng (OS 100 % trên mẫu trong catalog; công cụ Windows ≥
90 % trên năm công cụ Bảng 6), độ phủ tối thiểu, và mỗi catalog chạy evaluator **một lần**.

Hai catalog được chấm:
1. **Chỉ bài báo**: con số tái hiện.
2. **Bài báo + tự đo vòng 2** (sáu profile vòng 1 + P1 + P2): con số mở rộng, dùng cho ngưỡng.

Ngoài ra báo cáo thêm, không dùng cho ngưỡng: catalog vòng 1 (commit trước bản triển khai), để
thấy P1 và P2 thay đổi gì.

**Điểm dừng:**
- Catalog vòng 2 đạt cả hai ngưỡng và đủ độ phủ: đề xuất đóng #22, ghi rõ ngưỡng đạt nhờ profile
  tự đo (vòng 1 và vòng 2). Con số của catalog bài báo vẫn được công bố là kết quả tái hiện.
- Không đạt: công bố kết quả, giữ #22 mở. Không chỉnh luật trên tập này.
- Thiếu độ phủ: công bố phần đo được. Người hướng dẫn quyết định.

## 6. Giới hạn đã biết trước

- Bandizip 6.29 với tên chỉ có ASCII gần trùng zipfldr. Ở biến thể `contents` của cây chỉ có
  ASCII, hai bố cục chỉ còn khác ở ZIP lồng. Cây vòng 2 có tên tiếng Việt và tiếng Hàn trong mẫu
  Bandizip, nên tập kiểm tra không đo trường hợp xấu nhất này.
- Bố cục Send to có thể đổi theo bản Windows. Profile P1 chỉ được đo trên 10.0.26200; tập kiểm
  tra chạy trên 10.0.26300.
- Các giới hạn của vòng 1 (tập nhỏ, không mù, host và VM không độc lập hoàn toàn) vẫn giữ.

## Phụ lục A. Kiểm tra mục 3.2 trên tập phát triển (9/12/2026, trước mẫu kiểm tra đầu tiên)

So `main` (`ba9080a`) với nhánh này (`8770d8e`, đã có P1, P2 và sửa đổi 1). Evaluator
`experiments/evaluate_classifier.py`, predictor `api`, rồi chạy lại catalog vòng 2 bằng predictor
`cli`: kết quả từng mẫu giống hệt bản `api`. So từng mẫu theo `predicted`, `outcome`,
`os_outcome`, `top_candidates` và `top_score`.

| Tập | Catalog | Kết quả |
| --- | --- | --- |
| Vòng 1, tập kiểm tra (`metadata.json` SHA-256 `779b3202…f918`, 35 mẫu + 10 mẫu tác giả) | bài báo | giống hệt `main` ở cả 45 dòng; công cụ đúng 16/27 như #45 |
| như trên | bài báo + tự đo | chỉ đổi đúng 4 mẫu `UNKNOWN` của #45, cả 4 thành `correct`. Công cụ đúng 23/27 → **27/27**, Windows 15/19 → **19/19**. Không có `wrong` hay `AMBIGUOUS` |
| Tập tự sinh 25/11 (`data/metadata.json` SHA-256 `998b256d…2510`, 26 mẫu dùng được) + PKZIP của tác giả | bài báo | giống hệt `main` ở cả 50 dòng |
| như trên | bài báo + tự đo | giống hệt `main` ở cả 50 dòng. OS 18/18, Windows 12/12. Tác giả: OS 15/17, Windows 10/10, như trước |

Các mẫu vẫn chưa đúng đều đã như vậy trên `main`:
- 2 mẫu `ditto` ngoài catalog (`UNKNOWN`);
- 2 mẫu macOS của tác giả (`set4-MAC_compress` `AMBIGUOUS`, `set4-MAC_zip` `wrong`).

Cả hai điều kiện của mục 3.2 đều đạt. Con số 27/27 là trên tập phát triển, nơi P1 và P2 được đo,
nên **không** phải kết quả nghiệm thu.

## Phụ lục B. Sửa đổi 2 (sau lần chạy evaluator đầu tiên): nhãn đúng của run `heldout2`

**Phát hiện.** Lần chạy đầu cho ba catalog (9/12/2026, bundle `metadata.json` SHA-256
`55bf76c8…c326`, đã đăng trên #22 trước khi chạy) báo `insufficient_coverage`. Nguyên nhân:
WinZip, Compressed folder và mọi mẫu Ubuntu bị xếp vào "ngoài catalog".

**Nguyên nhân.** `ground_truth` trong `experiments/evaluate_classifier.py` chỉ dùng cách gán nhãn
của tập held-out (mục 5 vòng 1: OS từ `os_label`, công cụ từ `tool_id`) khi run có
`set == "heldout"`. Run `heldout2` rơi về nhánh của tập phát triển cũ. Nhánh đó chỉ biết 7-Zip,
WinRAR, Bandizip và không có nhãn Ubuntu. Lỗi này nằm ở phần gán **nhãn đúng**, không nằm ở
classifier. Mục 5 của bản đăng ký này yêu cầu giữ nguyên cách đếm của vòng 1, nên kết quả lần
chạy đầu không đúng với điều đã đăng ký.

**Sửa.** `HELDOUT_SETS = ("heldout", "heldout2")`. Test mới yêu cầu tập này bằng đúng các bộ cây
của `prepare_heldout.py`. Không có luật, profile, ngưỡng hay mẫu nào thay đổi.

**Cách chạy lại.** Mỗi catalog được chấm lại đúng một lần nữa với evaluator đã sửa. Báo cáo ghi
cả lần chạy đầu và kiểm tra rằng, ở mọi mẫu, `candidates` (dự đoán của classifier) giống hệt lần
chạy đầu. Chỉ có nhãn đúng và các con số đếm thay đổi. Ba báo cáo của lần chạy đầu được giữ lại
làm bằng chứng. Catalog vòng 1 được chạy từ `main` (`ba9080a`) với cùng hai dòng sửa ở evaluator.
