# Kịch bản demo giao diện web zip-fingerprint

Thời lượng: khoảng 8 phút, gồm 6 phần. Mỗi phần trả lời một câu hỏi mà người xem hay
đặt ra. Tất cả tệp ZIP được tạo **ngay trong buổi demo** bằng công cụ thật, nên người xem
thấy kết quả không được chuẩn bị sẵn.

Mọi kết quả ghi trong tài liệu này đã chạy thử trên Windows 11 với 7-Zip 26.04,
WinRAR 6.23, Windows PowerShell 5.1 và PowerShell 7.6. Nếu phiên bản trên máy demo khác,
hãy chạy thử lại trước buổi demo, vì header có thể đổi theo phiên bản (xem phần 3).

## Chuẩn bị (trước buổi demo)

1. Mở terminal ở thư mục repo và khởi động server:

   ```powershell
   zip-fingerprint serve        # hoặc: $env:PYTHONPATH="src"; python -m zip_fingerprint serve
   ```

   Mở `http://127.0.0.1:8765` trong trình duyệt và phóng to cửa sổ.
2. Tạo thư mục làm việc có vài tệp, trong đó có một tên tiếng Việt:

   ```powershell
   $D = "$env:USERPROFILE\Desktop\demo-zip"
   New-Item -ItemType Directory -Force "$D\src\sub" | Out-Null
   "bao cao" | Set-Content "$D\src\a.txt"
   "anh"     | Set-Content "$D\src\sub\b.txt"
   "x"       | Set-Content "$D\src\tiếng-việt.txt"
   "moi them"| Set-Content "$D\new.txt"
   ```

3. Chuẩn bị sẵn:
   - cửa sổ Explorer mở thư mục `demo-zip`;
   - file báo cáo `.docx` của nhóm (tạo bằng python-docx);
   - cặp mẫu Case 2 có trong `data/modified_samples` (nút nạp sẵn trong tab 2).

## Phần 1 · Đặt vấn đề (30 giây)

> "Một tệp ZIP thu được trong điều tra: ai tạo ra nó, có bị sửa không? Công cụ của nhóm
> trả lời chỉ bằng cách đọc header, không giải nén nội dung."

Mở tab **1 · Phân tích ZIP** và chỉ vào dòng chú thích "chỉ đọc header, không giải nén".

## Phần 2 · Nhận diện công cụ tạo tệp (2 phút)

Tạo hai tệp ngay trước người xem:

```powershell
& "C:\Program Files\7-Zip\7z.exe" a -tzip "$D\7zip.zip" "$D\src\*"
& "C:\Program Files\WinRAR\WinRAR.exe" a -afzip -r -ep1 -ibck "$D\winrar.zip" "$D\src\*"
```

1. Kéo `7zip.zip` vào tab 1. Lần lượt chỉ vào:
   - **byte map:** các khối LFH, dữ liệu, Central Directory, EOCD (rê chuột để thấy offset);
   - **bảng entry:** `made by 63` và chip `0x000A NTFS` trên mọi entry;
   - **hai thẻ kết quả:** cả luật bài báo và profile tự đo đều ra **Windows · 7-Zip**.
2. Kéo `winrar.zip` vào.
   - Bảng entry đổi sang `made by 31`.
   - Thẻ **"Luật bài báo"** ra **7-Zip, tức là sai**. Thẻ **"Bài báo + profile tự đo"**
     ra **WinRAR, đúng**.

> "Luật trong bài báo năm 2021 không còn tách được các công cụ hiện nay. Nhóm đo lại công
> cụ thật và bổ sung profile; trên tập kiểm tra giữ riêng, độ chính xác công cụ Windows
> tăng từ 9/19 lên 19/19."

Nếu có thời gian, nén thêm bằng PowerShell để cho thấy thêm một dấu vân tay khác:
`Compress-Archive -Path "$D\src\*" -DestinationPath "$D\ps.zip"`. Kết quả: luật bài báo
ra "Compressed folder", còn profile tự đo ra đúng "PowerShell Compress-Archive".

## Phần 3 · Tệp lạ, không có trong catalog (1 phút)

Mục tiêu là trả lời câu hỏi "ném một tệp không có trong tập test vào thì sao?".

1. Giải thích trước: bộ phân loại **không tra cứu tệp** trong cơ sở dữ liệu. Nó so cấu
   trúc header với luật của từng công cụ, nên mọi tệp do 7-Zip hay WinRAR tạo ra đều nhận
   được, kể cả tệp vừa tạo ở phần 2.
2. Tạo một ZIP bằng một công cụ **không có trong catalog**, ví dụ thư viện Python:

   ```powershell
   python -c "import zipfile; z=zipfile.ZipFile(r'$D\python.zip','w',zipfile.ZIP_DEFLATED); z.write(r'$D\src\a.txt','a.txt'); z.close()"
   ```

3. Kéo vào tab 1:
   - luật bài báo ra **Compressed folder (sai)**, vì cấu trúc của Python trùng với
     Windows Explorer;
   - profile tự đo ra **AMBIGUOUS** (đồng hạng Bandizip và Compressed folder).

> "Khi một công cụ lạ ghi header giống công cụ đã biết, phương pháp có thể nhầm. Profile
> tự đo không đoán bừa mà báo đồng hạng. Đây là giới hạn thật của mọi phương pháp chỉ dựa
> vào cấu trúc."

## Phần 4 · Phát hiện sửa đổi **không cần tệp gốc**: Case 1 (1,5 phút)

Mục tiêu là trả lời câu hỏi "không biết tệp ban đầu thì nhận biết thay đổi thế nào?".

Dùng PowerShell 7 thêm một tệp vào ZIP mà 7-Zip đã tạo:

```powershell
Copy-Item "$D\7zip.zip" "$D\da-sua.zip"
pwsh -NoProfile -Command "Compress-Archive -Update -Path '$D\new.txt' -DestinationPath '$D\da-sua.zip'"
```

1. Chỉ đưa **một tệp** `da-sua.zip` vào tab 1, không đưa bản gốc.
2. Bảng entry cho thấy:
   - bốn entry cũ vẫn là `made by 63` + `0x000A`;
   - `new.txt` là `made by 20`, không có extra field.
3. Khối "Truy vết đa nguồn gốc" báo **Case 1: CÓ vân tay hỗn hợp**, chỉ dấu
   `INCOMPATIBLE_ENTRY_FINGERPRINTS`.

> "Một tệp ZIP do một phần mềm tạo ra thì mọi entry mang cùng dấu vân tay. Ở đây có hai
> dấu vân tay trong cùng một tệp, nên chắc chắn có phần mềm thứ hai đã thêm entry. Không
> cần bản gốc."

Lưu ý: thẻ phân loại vẫn ra 7-Zip, vì đa số entry là của 7-Zip. Kết luận về sửa đổi nằm
ở khối truy vết, không nằm ở thẻ phân loại.

Không dùng Windows PowerShell 5.1 cho bước này. Bản 5.1 ghi lại cả các entry cũ
(made by 63 → 10), nên kết quả lẫn cả Case 1 và Case 2, khó giải thích trong thời gian
ngắn.

## Phần 5 · Khi phải có bản trước: Case 2 (1,5 phút)

1. Mở tab **2 · So sánh / Case 2**, bấm **"Nạp mẫu Case 2: 7-Zip → Bandizip xóa tệp"**.
2. Chỉ vào băng **"Phát hiện Case 2"** và hai cột:
   - `target.txt` bị gạch ngang;
   - ba entry còn lại viền đỏ với `version_made_by 63 → 20`, extra field đổi;
   - payload giữ nguyên.

> "Bandizip xóa một tệp nhưng ghi lại toàn bộ archive, nên mọi entry còn lại mang dấu vân
> tay Bandizip. Nhìn một mình tệp sau thì giống như Bandizip tạo từ đầu. Trường hợp này bắt
> buộc phải có bản trước: tệp đính kèm email cũ, bản sao lưu, hay phiên bản trên cloud."

Tùy chọn: đưa `da-sua.zip` của phần 4 vào tab 2 cùng `7zip.zip` làm bản trước. Kết quả là
**"Không phải Case 2"**, phạm vi "không entry nào bị ghi lại", 1 entry thêm mới. Hai phần
liền nhau cho thấy rõ sự khác nhau giữa Case 1 và Case 2.

**Không** đưa riêng `after.zip` của cặp Case 2 vào tab 1 để minh họa. Với luật bài báo,
bộ truy vết báo nhầm là Case 1 trên tệp này. Đây là kết quả đã ghi trong catalogue mẫu.

## Phần 6 · Tài liệu Office và BMAC (1,5 phút)

1. Tab **4 · Tài liệu OOXML**: kéo file báo cáo `.docx` của nhóm vào.
   - Kết quả: phần mềm tạo **python-docx/openpyxl**, kèm cảnh báo **nghi bị sửa sau khi
     tạo**.
   - Giải thích: báo cáo do python-docx dựng, Word lưu lại, rồi python-docx ghi lần cuối.
     Cấu trúc ZIP và `docProps/app.xml` mâu thuẫn nhau, nên phát hiện được mà không cần
     bản gốc.
   - Nói luôn giới hạn hiển thị trên màn hình: thay `app.xml` bằng bản template thì né
     được (0/5).
2. Tab **3 · BMAC**: để mặc định **EEER** và bấm "Tra Bảng 8". Kết quả có 7-Zip, WinZip,
   Bandizip.
   - Đổi B thành R và A thành R (tức **RERR**), tra lại. Kết quả chỉ còn **WinRAR**, kèm
     cảnh báo đảo ngược thời gian.

> "Ngay cả sau khi giải nén, dấu thời gian của tệp trên NTFS vẫn cho biết công cụ giải
> nén."

## Kết (15 giây)

> "Tóm lại, chỉ từ header công cụ trả lời được ai tạo tệp, có bị thêm entry không, và
> giải nén bằng gì. Case 2 cần bản trước để so. Mọi kết quả trên tập kiểm tra đều được
> đăng ký trước và công bố cả khi âm."

## Câu hỏi thường gặp

- **Tệp vừa tạo có nằm trong tập huấn luyện không?** Không. Phương pháp không học từ tệp
  mẫu; nó áp luật cấu trúc. Tệp ở phần 2 được tạo ngay trong buổi demo.
- **Sao có lúc 7-Zip ra AMBIGUOUS?** Với luật bài báo, mẫu có thư mục và extra field
  giống nhau giữa nhiều công cụ cho cùng điểm. Ví dụ mẫu 7-Zip có sẵn trong danh sách mẫu
  demo cho ra đồng hạng 4 công cụ.
- **Windows "Send to → Compressed folder"?** Có thể nén thêm bằng chuột phải trong buổi
  demo, nhưng bước này **chưa chạy thử** trong tài liệu này, vì là thao tác GUI. Hãy thử
  trước nếu muốn đưa vào.
