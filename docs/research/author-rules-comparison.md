# Đối chiếu bảng luật của tác giả (`file_list.py`) với `rules.py`

**Ngày:** 09/12/2026. **Liên quan:** #22, #17 (mục 7 của
[audit kho tác giả](author-repo-audit.md)).

## Kết luận

1. **`rules.py` đọc sai điều kiện của extra `0x7075` cho WinRAR và WinZip.**
   - **Hai nguồn của tác giả:** extra này chỉ xuất hiện khi tên file lưu bằng **CP949**, tức Windows
     tiếng Hàn. Bảng 6 và `file_list.py` đều ghi như vậy.
   - **Classifier của dự án:** chờ `0x7075` mỗi khi tên file có ký tự ngoài ASCII, kể cả khi tên lưu
     bằng UTF-8.
   - **Hệ quả trên tập `heldout2`:** cả 6 mẫu WinRAR và WinZip đều bị trừ điểm ở tín hiệu này. Đây là
     một trong các nguyên nhân khiến catalog bài báo gán chúng thành 7-Zip.
2. **Chính bảng luật của tác giả cũng không tách được 7-Zip, WinRAR và Bandizip.**
   - Có 16 vector giống hệt nhau giữa hai hoặc ba nhãn.
   - Code của tác giả so khớp chính xác từng vector rồi trả về **mọi** nhãn khớp, không chấm điểm
     và không phá thế hòa.
3. **Không nguồn nào dùng `version_made_by`.** Trên công cụ hiện nay, đây là trường tách được ba
   công cụ trên (7-Zip 63, WinRAR 31, Bandizip và WinZip 20). Profile tự đo của dự án dùng trường này.
4. **Hai nguồn của tác giả đều đã cũ ở một điểm.** Cả hai cho rằng WinRAR không nén lại ZIP lồng.
   WinRAR 6.23 và 5.91 đều nén lại (method 8).

Việc sửa `rules.py` theo điểm 1 **không** được làm trong tài liệu này. Lý do ở mục 5.

## 1. Nguồn và cách đọc

| File | Nguồn | SHA-256 | Kích thước |
| --- | --- | --- | --- |
| `file_list.py` | Software Heritage, `sha1_git:65dab458…` | `b138b9b4…65cbc0` | 18085 byte |
| `zip_fingerprint.py` | Software Heritage, `sha1_git:26537907…` | `d952a429…c4d20fd3` | 15034 byte |

- SHA-256 của cả hai file khớp với [audit](author-repo-audit.md#phụ-lục-định-danh-software-heritage).
- Hai file được đọc như văn bản. Bảng luật được tách bằng `ast.literal_eval` trên các literal của
  danh sách. **Không chạy** code của tác giả.
- Bytes không được commit vào repo.

Mọi nhận định về hành vi code của tác giả ở đây đều là **đọc tĩnh**.

## 2. Cách so khớp: liệt kê và trùng khớp chính xác

`presume_program()` tạo một vector đặc trưng rồi so bằng `==` với 114 vector trong `rtn_program`.
Kết quả là danh sách **mọi** nhãn có vector trùng; không có trọng số và không có bước chọn một nhãn.
Bài báo (Algorithm 1–3) và `classifier.py` thì chấm điểm có trọng số.

Vector của nhóm Windows có 9 phần tử:

| # | Đặc trưng | Hàm | Giá trị |
| --- | --- | --- | --- |
| 0 | Extra của LFH | `check_local_extra_field` | `7570` nếu cả archive chỉ có đúng một extra ở LFH; `N/A` nếu không có |
| 1 | `create_system` | `check_creating_system` | 0 |
| 2 | Có tên tiếng Hàn | `is_korean_file` | `korean_file` / `no_korean_file` |
| 3 | Extra ở CDH | `check_central_extra_field` | `0x0A00`, `0x0A00+0x7570`, `0x7570+0x0A00`, `N/A` |
| 4 | Nano giây của `0x000A` | `check_time_nanoseconds` | `.fffffff`, `.fff0000`, `.0000000`, `N/A` |
| 5 | Mã hóa tên | `is_korean_file` | `UTF8` / `CP949` |
| 6 | Header thư mục | `check_header_of_folder` | `folder_with_header` / `N/A` |
| 7 | ZIP lồng | `check_inner_zip_file` | `double_zipping` (chỉ thấy 1 EOCD), `no_double_zipping`, `N/A` |
| 8 | Thứ tự entry | `check_compression_order` | `alphabetical_order` / `different_order` |

### 2.1 Các vector trùng giữa các nhãn

| Nhóm nhãn | Số vector trùng | Trường hợp |
| --- | --- | --- |
| 7-Zip, Bandizip, WinRAR | 4 | Không có tên tiếng Hàn, ZIP lồng `N/A` hoặc `no_double_zipping` |
| 7-Zip, Bandizip | 2 | Không có tên tiếng Hàn, `double_zipping` |
| Bandizip, WinRAR | 4 | Tên CP949 |
| 7-Zip, WinRAR | 4 | Tên tiếng Hàn lưu UTF-8 |
| macOS zip, Ubuntu zip | 2 | UID/GID không phải giá trị mặc định |

Với cây chỉ có tên ASCII, code của tác giả trả về ba nhãn 7-Zip, Bandizip và WinRAR cùng lúc. Kết quả
này khớp với hiện tượng hòa điểm mà #22 ghi nhận từ ngày 25/11.

## 3. Đối chiếu từng điểm với `rules.py`

| Điểm | `file_list.py` | Bảng 6/7 ([bản tóm tắt](comprehensive-paper-guide.md#41-ma-trận-windows-bảng-6-bài-báo)) | `rules.py` và `classifier.py` | Đánh giá |
| --- | --- | --- | --- | --- |
| `0x7075` của **WinRAR** | Chỉ khi tên lưu CP949. Tên tiếng Hàn lưu UTF-8 thì chỉ có `0x0A00`. | EN: không có; KR: có | Chờ `0x7075` khi tên có ký tự ngoài ASCII, bất kể mã hóa | **Lệch** |
| `0x7075` của **WinZip** | Chỉ khi tên lưu CP949 | EN: không có; KR: có | Như WinRAR | **Lệch** |
| `0x7075` của **Bandizip** | Có cả khi tên lưu UTF-8 lẫn CP949 | EN: không có; KR: có | Chờ khi tên ngoài ASCII | Khớp `file_list.py`, lệch bản tóm tắt Bảng 6 |
| `0x7075` của 7-Zip | Không bao giờ | Không có | Không có | Khớp |
| Thứ tự extra ở CDH | WinZip `0x7570+0x0A00`; WinRAR, Bandizip `0x0A00+0x7570` | Như cột trái | Như cột trái | Khớp |
| Nano giây | WinZip `.fff0000`; 7-Zip, WinRAR, Bandizip `.fffffff`; Compressed folder `N/A` | Như cột trái | Như cột trái | Khớp. Không luật nào chấp nhận `.0000000` |
| ZIP lồng: WinRAR, Compressed folder | Không bao giờ `double_zipping` | Không nén lại | `double_zipping_behavior=False` | Khớp (nhưng xem mục 4) |
| ZIP lồng: 7-Zip, Bandizip, WinZip | Chấp nhận cả 3 giá trị, nên không phân biệt được gì | Có nén lại | `True`, có chấm điểm | `rules.py` chặt hơn tác giả |
| Thứ tự entry | WinRAR chấp nhận `different_order`; nhãn khác chỉ `alphabetical_order` | Theo bảng chữ cái | Theo bảng chữ cái cho mọi công cụ | Lệch nhỏ |
| Header thư mục gốc | Không đo. `check_header_of_folder` chỉ hỏi có thư mục không rỗng nào có header hay không; Compressed folder được chấp nhận `folder_with_header` | Compressed folder không tạo | `root_folder_header_exists=False` | `rules.py` theo bài báo; code tác giả không cài đặt |
| `version_made_by` | Không dùng | Không có | Không dùng (chỉ profile tự đo dùng) | — |
| Ubuntu 7-Zip | **Không có nhãn** | Có | Có | Thiếu trong code tác giả |
| macOS so với Ubuntu (`zip`) | Chỉ tách qua UID/GID mặc định | NFD và NFC, UID/GID | NFD và NFC, UID/GID | `rules.py` đầy đủ hơn |
| Độ dài `0x5455` ở CDH, `__MACOSX`, data descriptor | 13 với Compress, 5 với `zip`; `__MACOSX` chỉ có ở macOS Compress; data descriptor ở cả hai Compress | Như cột trái | Như cột trái | Khớp |
| UID/GID macOS Bandizip | Bắt buộc (501, 20) | (501, 20) | (501, 20) | Khớp |

Một số điểm trong code của tác giả, đọc tĩnh:
- **Điều kiện nhánh Windows** là `local == '7570' or local == 'N/A' and creating_sys == 0`. Do thứ
  tự ưu tiên của toán tử, nhánh `7570` không kiểm `create_system`.
- **Từ hai extra ở LFH trở lên** (ví dụ Bandizip với hai tên tiếng Hàn), `check_local_extra_field`
  trả về một danh sách chứ không phải chuỗi `'7570'`, nên không luật nào khớp. Mẫu của tác giả chỉ
  có một file tiếng Hàn.
- **CDH chỉ có `0x7570`, không có `0x0A00`** (bố cục Bandizip 6.29 của #45):
  `check_central_extra_field` trả về `None`, nên không luật nào khớp. Điều này nhất quán với kết quả
  `UNKNOWN` của catalog bài báo.

## 4. Áp vào các lỗi của catalog bài báo trên `heldout2`

Đây là chẩn đoán **sau khi đánh giá**. Mình đọc header của các mẫu đã công bố bằng parser
`zipfile` của Python. Không có con số nghiệm thu nào được tính lại.

| Mẫu | `version_made_by` | Tên ngoài ASCII | Extra LFH / CDH | ZIP lồng | Lý do `classifier.py` trừ điểm (catalog bài báo) |
| --- | --- | --- | --- | --- | --- |
| WinRAR 6.23 và 5.91 (4) | 31 | 2 tên, cờ UTF-8 | không có / `0x000A` | method 8, 1 EOCD | `unicode_extra_field_variant` (chờ `0x7075`), `double_zipping`, nano giây |
| WinZip 29 (2) | 20 | 2 tên, cờ UTF-8 | không có / `0x000A` | method 8, 1 EOCD | `unicode_extra_field_variant` (chờ `0x7075`), nano giây |
| 7-Zip (mọi mẫu) | 63 | 2 tên, cờ UTF-8 | không có / `0x000A` | method 8 | chỉ nano giây |

Cả bốn ứng viên đều bị trừ ở nano giây, vì classifier đọc `0000000`. Riêng 7-Zip còn được **cộng**
điểm ở `unicode_extra_field_variant`, vì luật của nó không chờ `0x7075`.

Theo Bảng 6 và `file_list.py`:
- **WinRAR và WinZip với tên UTF-8 đáng lẽ không có `0x7075`.** Như vậy tín hiệu trừ điểm đầu tiên
  là do `rules.py` đọc sai.
- **WinRAR vẫn bị trừ ở `double_zipping`**, theo cả hai nguồn của tác giả. Đây là chỗ cả hai nguồn
  đã cũ.
- **Nano giây bị nhiễu bởi chính tập kiểm tra.** Cây `heldout`/`heldout2` cố định mtime ở giây tròn
  để byte lặp lại được. Classifier đọc nano giây từ mtime, nên mọi công cụ đều cho `0000000`. Không
  luật nào của bài báo hay của tác giả chấp nhận giá trị này. Tín hiệu `fff0000` vốn dùng để nhận
  WinZip vì thế không thể xuất hiện trên tập kiểm tra.

Đọc tĩnh, bảng của tác giả nhiều khả năng cũng gán các mẫu WinRAR thành 7-Zip. Lý do là luật WinRAR
không chấp nhận `double_zipping`, còn 7-Zip thì có. Kết luận này chưa được kiểm bằng cách chạy code
của tác giả.

## 5. Việc nên làm và việc không làm

**Không sửa `rules.py` dựa trên tài liệu này.** Lỗi được tìm ra trên tập `heldout2`, nên mọi con số
tính lại trên tập đó chỉ là thăm dò, giống quy tắc §3.5 của báo cáo tái lập. Nếu muốn sửa thì cần:
1. **Đăng ký trước.** Biến thể `0x7075` của WinRAR và WinZip chỉ áp khi có tên lưu bằng CP949, tức
   không bật cờ UTF-8, theo Bảng 6. Bandizip giữ nguyên vì `file_list.py` ghi nó có `0x7075` cả với
   UTF-8.
2. **Ghi đây là sửa cài đặt cho đúng bài báo**, không phải thêm profile. Con số tái lập của
   catalog bài báo sẽ đổi.
3. **Đo trên tập mới.** Tập mới nên có biến thể mtime **không** tròn giây, để tín hiệu nano giây đo
   được.

**Việc còn lại từ audit, chưa làm:**
- chạy code của tác giả trong môi trường cô lập;
- kiểm kê các bộ mẫu bị xóa ngày 15/04/2021.
