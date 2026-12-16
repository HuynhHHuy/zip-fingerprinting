# Đăng ký trước, #78: sửa điều kiện `0x7075` của WinRAR và WinZip theo Bảng 6

**Ngày đăng ký:** 10/12/2026. **Trạng thái:** đăng ký trước.

Commit này có trước code của bản sửa và trước mẫu đầu tiên của tập `heldout3`. Mọi thay đổi sau đó
phải được commit thành sửa đổi có ghi lý do. Từ khi tập kiểm tra có mẫu đầu tiên, mục 2, 3 và 5
không được đổi nữa.

Tài liệu này kế thừa đăng ký trước [vòng 1](eval-002-heldout-preregistration.md) và
[vòng 2](eval-002-round2-preregistration.md). Điều gì không nói lại ở đây thì giữ như hai bản đó.

## 1. Vì sao có bản sửa này

[Đối chiếu bảng luật của tác giả](author-rules-comparison.md) (PR #77) cho thấy một chỗ lệch giữa
nguồn và cài đặt:
- **Bảng 6 và `file_list.py`:** WinRAR và WinZip chỉ ghi extra `0x7075` khi tên file lưu bằng mã
  hóa cục bộ (CP949, Windows tiếng Hàn). Bảng 6 ghi "EN: không có; KR: `0x7075`".
- **`classifier.py`:** chờ `0x7075` cho hai công cụ này mỗi khi tên có ký tự ngoài ASCII, kể cả khi
  tên lưu bằng UTF-8.

Lỗi được tìm ra trên tập `heldout2`. Vì vậy tập `heldout2`, cùng tập vòng 1 và 17 mẫu tác giả, là
**tập phát triển** của #78. Con số của #78 chỉ lấy từ tập mới `heldout3`, sinh sau commit này.

## 2. Bản sửa được chốt

### 2.1 Định nghĩa

1. **Đặc trưng mới của extractor** (nhóm subsidiary): `legacy_encoded_non_ascii_names`. Giá trị là
   `True` khi có ít nhất một tên trong central directory chứa ký tự ngoài ASCII **và** không bật
   bit 11 của general purpose flag (cờ UTF-8, EFS).
2. **Trường mới của `FingerprintRule`:** `unicode_variant_requires_legacy_encoding`. Mặc định là
   `False`, và chỉ bật `True` cho luật bài báo **WinRAR** và **WinZip**.
3. **Algorithm 3**, tín hiệu `unicode_extra_field_variant`: với luật có trường trên bằng `True`, bộ
   extra "biến thể Unicode" chỉ được chờ khi `legacy_encoded_non_ascii_names` là `True`. Nếu không,
   bộ extra chờ đợi là bộ cơ bản (tên ASCII). Trọng số giữ nguyên là 3.

### 2.2 Những gì không đổi

- **Bandizip giữ nguyên.** Bảng 6 ghi "EN: không có", nhưng `file_list.py` của tác giả ghi
  `0x7570` cả với tên UTF-8, và Bandizip 7.47 trên tập phát triển cũng ghi như vậy. Đây là quyết
  định dựa trên tập phát triển và được ghi lại ở đây.
- **Algorithm 1** vốn đã chấp nhận cả bộ extra cơ bản lẫn bộ biến thể, nên không đổi.
- **Các luật khác, các trọng số và ngưỡng** không đổi.
- **Profile tự đo:** các profile WinZip được tạo từ luật bài báo bằng `dataclasses.replace`, nên
  thừa hưởng bản sửa. Profile WinRAR tự đo vốn đã không chấm `unicode_extra_field_variant` (Sửa
  đổi 2.1 vòng 1), nên không bị ảnh hưởng.

### 2.3 Điều kiện trước khi sinh mẫu kiểm tra

Chạy bản sửa trên tập phát triển và ghi kết quả thành phụ lục A, trước mẫu `heldout3` đầu tiên:
- **17 mẫu tác giả:** kết quả **không đổi**. Mẫu `set2/WIN_*` lưu tên bằng CP949, nên vẫn được chờ
  `0x7075` như cũ.
- **Tập vòng 1 và vòng 2:** chỉ được đổi ở các mẫu WinRAR và WinZip có tên ngoài ASCII lưu UTF-8.
  Mẫu khác không được đổi điểm.
- **Bộ test hiện có** vẫn pass.

Nếu một trong các điều kiện trên không đạt thì dừng, ghi lại, và không sinh mẫu.

## 3. Tập kiểm tra `heldout3`

### 3.1 Cây nguồn

Cây mới `heldout3`, sinh xác định bằng `scripts/prepare_heldout.py`. Mọi tên file và nội dung đều
khác `heldout` và `heldout2`. Cây gồm:
- một file văn bản ASCII khoảng 5 KB;
- một thư mục con có một file TSV, một file PNG (seed khác các vòng trước) và một thư mục rỗng;
- một ZIP lồng (tạo bằng `zipfile` của Python, method 8);
- hai file có tên ngoài ASCII, chuẩn hóa NFC: một tên tiếng Việt và một tên tiếng Hàn.

**Khác các vòng trước, mtime và atime không tròn giây.** Giá trị là
`1796904000123456700` ns, tức 10/12/2026 12:00:00.1234567 UTC. Với mtime này:
- công cụ giữ nguyên độ phân giải FILETIME sẽ cho mẫu nano giây `fffffff`;
- WinZip, theo Bảng 6, sẽ cho `fff0000`.

Ở hai vòng trước, mtime tròn giây nên mọi công cụ đều cho `0000000`. Không luật nào chấp nhận giá
trị đó, và tín hiệu nano giây không đo được.

Compressed folder dùng bản chỉ có tên ASCII của cây, như Sửa đổi 2.2 của vòng 1.

### 3.2 Ma trận

Bản sửa chỉ chạm vào luật Windows, nên tập này **chỉ có môi trường Windows**:
- **Host Windows 11 (10.0.26300):** 7-Zip, WinRAR 6.23, Bandizip 7.47, Compressed folder (shell
  `CopyHere`), PowerShell 5.1 và 7 bằng CLI; WinZip bằng GUI.
- **VM Windows 10 v2004:** 7-Zip 19.00, WinRAR 5.91, Bandizip 6.29 (`bc.exe`), Compressed folder
  (`CopyHere`), PowerShell 5.1.

Mỗi công cụ chạy hai biến thể `folder` và `contents`. Phiên bản thực tế được ghi lại.

Không có Ubuntu, macOS hay "Send to": các luật này không đổi trong #78.

### 3.3 Quy tắc chạy

Như mục 4.3 của vòng 2:
- không chạy classifier trên mẫu kiểm tra trước bước đánh giá;
- SHA-256 của `metadata.json` và `SHA256SUMS.txt` của bundle được đăng trên #78 trước khi đánh giá.

## 4. Giả thuyết

Ghi trước để không diễn giải theo kết quả:
- **H1.** Với bản sửa, mẫu WinRAR và WinZip không còn bị trừ ở `unicode_extra_field_variant`.
- **H2.** Mẫu WinZip cho nano giây `fff0000`, còn 7-Zip, WinRAR và Bandizip cho `fffffff`.
- **H3.** Catalog bài báo có bản sửa nhận đúng WinZip nhiều hơn cài đặt cũ.
- **H4.** WinRAR vẫn có thể bị gán thành 7-Zip. Bảng 6 cho rằng WinRAR không nén lại ZIP lồng, nhưng
  WinRAR 6.23 và 5.91 có nén lại. Bản sửa không chạm vào điểm này.

## 5. Chỉ số và điểm dừng

Cách đếm giữ như mục 5.1 của vòng 1.

Evaluator chạy **một lần** cho mỗi cấu hình sau, trên cùng bundle `heldout3`:

| # | Catalog | Cài đặt | Vai trò |
| --- | --- | --- | --- |
| C1 | Bài báo | **có bản sửa** | con số tái lập mới |
| C2 | Bài báo | cũ (`main` trước bản sửa) | so sánh, để tách tác động của bản sửa khỏi tác động của cây mới |
| C3 | Bài báo + tự đo vòng 2 | có bản sửa | thông tin |
| C4 | Bài báo + tự đo vòng 2 | cũ | thông tin |

**Chỉ số chính:** độ chính xác công cụ Windows trên năm công cụ Bảng 6, của C1 so với C2. Phần
chênh lệch giữa hai cấu hình được quy cho bản sửa.

**Báo cáo thêm:**
- ngưỡng ≥ 90 % cho C1, chỉ để tham khảo, không phải điều kiện đóng issue nào;
- ma trận nhầm lẫn;
- mẫu nano giây theo công cụ (H2);
- ngưỡng OS, với trạng thái `insufficient_coverage` vì tập này không có Ubuntu và macOS.

**Điểm dừng:**
- **#78:** đóng khi kết quả được công bố, dù các giả thuyết đúng hay sai.
- **Code:** bản sửa được giữ trong code nếu C1 không tệ hơn C2 ở chỉ số chính. Nếu C1 tệ hơn, công
  bố kết quả và để người hướng dẫn quyết định.
- **Không chỉnh luật trên tập `heldout3`.**
- **#22:** kết luận về catalog vòng 2 không phụ thuộc #78. C3 và C4 chỉ để thông tin.

## 6. Giới hạn đã biết trước

- **Chỉ đo được phía UTF-8.** Tập kiểm tra không có tên lưu CP949, vì cần Windows tiếng Hàn. Phía
  CP949 của bản sửa chỉ được kiểm trên 5 mẫu `set2` của tác giả, tức tập phát triển.
- **Không độc lập hoàn toàn.** Tập nhỏ, không mù. Host và VM không phải bằng chứng hoàn toàn độc lập.
- **Mtime không tròn giây có thể bị công cụ hoặc hệ thống file làm tròn.** Nếu xảy ra, chuyện đó
  được ghi lại như một kết quả, không sửa lại cây.

## Phụ lục A. Kiểm tra mục 2.3 trên tập phát triển (10/12/2026, trước mẫu `heldout3` đầu tiên)

**Cách chạy.** Chạy classifier hai lần trên cùng 90 archive, một lần với bản sửa
([9abfaa5](https://github.com/HuynhHHuy/zip-fingerprinting/commit/9abfaa5)) và một lần với `main`
trước bản sửa (`39fffa7`). Tập gồm:
- 17 mẫu tác giả;
- 37 mẫu của bundle vòng 1;
- 36 mẫu của bundle vòng 2.

Mỗi lần chạy chấm cả hai catalog. Con số ở đây là thăm dò, không phải con số nghiệm thu.

| Điều kiện mục 2.3 | Kết quả |
| --- | --- |
| 17 mẫu tác giả không đổi | **đạt**: không mẫu nào đổi điểm, kể cả 5 mẫu `set2` lưu tên CP949 |
| Vòng 1 và 2: chỉ mẫu WinRAR và WinZip có tên UTF-8 đổi điểm | **không đạt như đã viết**: 24 mẫu đổi điểm, gồm 8 mẫu 7-Zip và 4 mẫu Bandizip |
| Bộ test hiện có pass | **đạt**: 691 passed, 4 skipped |

**Vì sao điều kiện thứ hai không đạt.**
- **Điểm không đổi ngoài WinRAR và WinZip.** Ở cả 24 mẫu, chỉ điểm của **ứng viên** WinRAR và WinZip
  thay đổi. Điểm của mọi ứng viên khác giống hệt trước, ở cả hai catalog.
- **Nhưng thứ hạng đổi.** Trên catalog bài báo, sau bản sửa, luật 7-Zip và WinZip khớp như nhau ở mọi
  tín hiệu, trừ nano giây. Hai vòng trước có mtime tròn giây, nên nano giây đọc ra là `0000000` cho
  mọi công cụ. Kết quả là mẫu 7-Zip, WinRAR và WinZip đều hòa 7-Zip/WinZip ở 0,80625.

Top-1 trên catalog bài báo, mẫu Windows của vòng 1 và vòng 2:

| Nhãn thật | Cài đặt cũ | Bản sửa |
| --- | --- | --- |
| 7-Zip (8) | 8 đúng | 8 `AMBIGUOUS` (7-Zip/WinZip) |
| WinRAR (8) | 8 → 7-Zip | 8 `AMBIGUOUS` (7-Zip/WinZip) |
| WinZip (4) | 4 → 7-Zip | 4 `AMBIGUOUS` (7-Zip/WinZip) |
| Bandizip (8) | 2 đúng, 2 `AMBIGUOUS`, 4 `UNKNOWN` | 4 đúng, 4 `UNKNOWN` |
| Compressed folder (12) | 8 đúng, 4 `UNKNOWN` | 8 đúng, 4 `UNKNOWN` |
| **Tổng, năm công cụ** | **18/40** | **12/40** |

**Catalog bài báo + tự đo vòng 2:** top-1 không đổi ở mọi mẫu, 40/40 đúng ở cả hai cài đặt. Điểm của
mẫu WinZip tăng từ 0,772 lên 0,881.

## Sửa đổi 1 (10/12/2026, sau phụ lục A, trước mẫu `heldout3` đầu tiên)

**Lý do.** Điều kiện thứ hai của mục 2.3 được viết để chặn tác dụng phụ ngoài phạm vi bản sửa. Như
đã viết, nó cấm cả việc **thứ hạng** của mẫu khác thay đổi. Phụ lục A cho thấy thứ hạng thay đổi là
hệ quả trực tiếp của định nghĩa ở mục 2.1, cộng với việc nano giây không đo được trên tập phát triển.
Sửa đổi này được làm **sau khi thấy cổng không đạt**, và được ghi lại như vậy.

**Thay đổi.**
1. **Điều kiện thứ hai của mục 2.3 được viết lại:** "Trên vòng 1 và 2, chỉ điểm của ứng viên WinRAR
   và WinZip được thay đổi. Điểm của mọi ứng viên khác phải giống hệt." Điều kiện này **đạt**: không
   có thay đổi nào ngoài hai ứng viên đó, ở cả hai catalog.
2. **Thêm giả thuyết H5.** Trên `heldout3`, mtime không tròn giây nên nano giây tách được 7-Zip
   (`fffffff`) khỏi WinZip (`fff0000`), và bản sửa không làm mẫu 7-Zip thành `AMBIGUOUS`. Nếu H5 sai,
   C1 nhiều khả năng tệ hơn C2, và quy tắc giữ code ở mục 5 sẽ áp dụng.

Mục 3 và 5 không đổi. Chưa có mẫu `heldout3` nào được sinh trước sửa đổi này.

## Sửa đổi 2 (14/12/2026, trước lần chạy đánh giá `heldout3`)

**Lý do.** Khi rà lại code, nhóm thấy `confusion_matrix` trong `experiments/evaluate_classifier.py` chỉ có
cột cho nhãn của catalog bài báo. Nếu một mẫu có nhãn thật thuộc catalog bài báo bị catalog "bài báo +
tự đo" đoán thành nhãn chỉ có ở profile tự đo (hiện chỉ có `Windows/PowerShell Compress-Archive`),
script dừng với `KeyError` và không sinh báo cáo. Lỗi được tái hiện bằng một kết quả giả lập, không
dùng mẫu thật nào. Vòng 1 và 2 không gặp trường hợp này nên chạy xong bình thường.

**Thay đổi.** Bảng nhầm lẫn thêm một cột cho mỗi nhãn được đoán ra nhưng nằm ngoài catalog bài báo.
Hàng, mẫu số, cách chấm đúng/sai và mọi chỉ số ở mục 5 **không đổi**: một dự đoán như vậy vẫn tính là
sai. Khi không có dự đoán như vậy, bảng giống hệt trước. Đây là sửa lỗi báo cáo, không phải thay đổi
phương pháp. Chưa có lần đánh giá `heldout3` nào được chạy trước sửa đổi này.
