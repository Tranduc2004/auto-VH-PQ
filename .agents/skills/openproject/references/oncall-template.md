# Mẫu báo cáo trực ca OpenProject (`Vận Hành`)

> [!CAUTION]
> **CHỈ DÙNG ĐỂ THAM KHẢO CẤU TRÚC & FORMAT.**
> Tuyệt đối **KHÔNG** sao chép số liệu, ngày giờ, mã ticket, tên người hay danh sách lỗi từ ví dụ bên dưới sang ca trực mới. Mọi con số phải lấy từ dữ liệu người dùng cung cấp hoặc đọc từ task OpenProject thật.

## Quy ước tiêu đề Task
```text
[OPERATION] Trực <tên ca> <DD/MM> <HH:MM> - <HH:MM> - <Tên người trực>
```
Ví dụ: `[OPERATION] Trực ca tối 1 03/12 18:00 - 00:30 - Khang Tran`

## Khung cấu trúc 4 mục chuẩn

```markdown
### 1. Bàn giao từ ca trước ([#<ID>](https://tasks.phuongquan.vn/projects/van-hanh/work_packages/<ID>/activity) — <Tên ca trước> <DD/MM> <HH:MM – HH:MM>)
- **Tình hình chung:** <Tóm tắt trạng thái ca trước, đơn treo `status=7`, tình trạng kho, điểm cần lưu ý — chỉ ghi theo dữ liệu thực tế>.
- **`sim_outbound` / Ticket theo dõi (nếu có):** <Mã ticket + trạng thái thực tế + hành động tiếp theo>.
- **Đã cập nhật / Tồn đọng khác (nếu có):**
  - <Đầu việc / NCC / hỗ trợ KD đang xử lý theo dữ liệu bàn giao>.

### 2. SLA thời điểm start ca (`<HH:MM DD/MM>` — mốc chốt `<HH:MM>`, lũy kế `<HH:MM – HH:MM>`)
- **Tổng hệ thống:** `<tổng GD>` GD — Thành công `<tỷ lệ%>` (`<số GD>`) | Thất bại `<tỷ lệ%>` (`<số GD>`...) | Đơn treo (`status=7`): `<số GD>` GD.
- **`vina_data`:** `<tổng GD>` GD — Thành công `<tỷ lệ%>` | Thất bại `<tỷ lệ%>` (`<số lỗi>` lỗi — `ssmedia`: `<tổng> / <lỗi>`, `momo`: `<tổng> / <lỗi>`; Top gói lỗi: ...).
  - **Nhóm lỗi (`<tổng>` GD — ...):** <Liệt kê đúng các nhóm lỗi và số lượng thực tế>.
- **`sim_inbound`:** `<tổng GD>` GD — Thành công `<tỷ lệ%>` | Thất bại `<tỷ lệ%>`.
- **`sim_outbound`:** `<tổng GD>` GD — Thành công `<tỷ lệ%>` | Thất bại `<tỷ lệ%>`.

### 3. Tình trạng kho SIM Inbound thời điểm start ca (`<HH:MM DD/MM>`)
- `<x> HẾT` | `<y> THẤP` | `<z> lệch đếm` | `<n> kho có ngưỡng`.
- <Nhận xét thực tế về ổn định kho / cảnh báo / người cần báo nếu có>.

### 4. Kế hoạch / Đầu việc theo dõi trong <tên ca> `<DD/MM>` (`<HH:MM – HH:MM>`)
- <Theo dõi SLA các nhóm dịch vụ & tình trạng kho dựa trên diễn biến thực tế>.
- <Tiếp tục các ticket / đầu việc bàn giao từ ca trước nếu có>.
- <Mốc chốt SLA cuối ca để bàn giao ca tiếp theo>.
```

---

## Phần II: Các mẫu Activity (Comment) hàng giờ & kết ca

> [!CAUTION]
> **NGUYÊN TẮC CỐT LÕI:**
> - Trước khi viết Activity mới, chạy `python3 openproject_cli.py get <ID> --comments` để lấy số liệu mốc trước đó — dùng để tính chính xác phần chênh lệch `tăng +X GD ... so với mốc HH:MM` và kế thừa đúng các đầu việc đang mở.
> - **Không bịa dữ liệu:** Nếu giờ hiện tại người dùng không cung cấp số liệu kho hoặc nhóm lỗi thì dùng **Form A** (không tự chèn số kho giả). Chỉ dùng **Form B** khi có kiểm kho hoặc phát sinh sự cố thực tế.

### Form A — Cập nhật hàng giờ (gọn, không kiểm kho / không sự cố mới)

```markdown
### Cập nhật tình trạng hệ thống lúc `<HH:MM DD/MM>` (lũy kế `<HH:MM – HH:MM>`)
- **Tổng hệ thống:** `<tổng GD>` GD — Thành công **`<tỷ lệ%>`** (`<số TC>`) | Thất bại **`<tỷ lệ%>`** (`<số TB>`) *(tăng `+<delta GD> GD` và `+<delta lỗi>` lỗi so với mốc `<HH:MM>`)*.
- **`vina_data`:** `<tổng>` GD — Thành công **`<tỷ lệ%>`** | Thất bại **`<tỷ lệ%>`** (`<số lỗi>` lỗi — `ssmedia`: `<tổng> / <lỗi>` lỗi, `momo`: `<tổng> / <lỗi>` lỗi). Top gói lỗi: `<Gói 1>` (`<số>`), `<Gói 2>` (`<số>`), ...
- **`sim_inbound`:** `<tổng>` GD — Thành công **`<tỷ lệ%>`** | Thất bại **`<tỷ lệ%>`**.
- **`sim_outbound`:** `<tổng>` GD — Thành công **`<tỷ lệ%>`** | Thất bại **`<tỷ lệ%>`**.
- **Đơn treo (`status=7`):** `<số> GD` (`ssmedia: <x>`, `momo: <y>`).
- **Đánh giá:** <Nhận xét thực tế dựa trên số liệu; tiếp tục theo dõi định kỳ trong ca>.
```

### Form B — Cập nhật trong ca có kiểm tra kho SIM Inbound hoặc phát sinh sự kiện

```markdown
### Cập nhật tình trạng hệ thống lúc `<HH:MM DD/MM>` (lũy kế `<HH:MM – HH:MM>`)

#### 1. Tình trạng SLA 3 nhóm dịch vụ
- **Tổng hệ thống:** `<tổng GD>` GD — Thành công **`<tỷ lệ%>`** (`<số TC>`) | Thất bại **`<tỷ lệ%>`** (`<số TB>`) *(tăng `+<delta GD> GD` ... so với mốc `<HH:MM>`)*.
- **`vina_data`:** `<tổng>` GD — Thành công **`<tỷ lệ%>`** | Thất bại **`<tỷ lệ%>`** (`<số lỗi>` lỗi — `ssmedia`: `<tổng> / <lỗi>` lỗi, `momo`: `<tổng> / <lỗi>` lỗi). Top gói lỗi: ...
- **`sim_inbound`:** `<tổng>` GD — Thành công **`<tỷ lệ%>`** | Thất bại **`<tỷ lệ%>`**.
  - **Sự kiện ghi nhận (nếu có):** <Mô tả đúng sự cố/đối tác/người đã liên hệ xử lý>.
- **`sim_outbound`:** `<tổng>` GD — Thành công **`<tỷ lệ%>`** | Thất bại **`<tỷ lệ%>`**.
- **Đơn treo (`status=7`):** `<số> GD` (`ssmedia: <x>`, `momo: <y>`).

#### 2. Tình trạng kho SIM Inbound (`<HH:MM DD/MM>`)
- <Số kho `HẾT` / `THẤP` / `lệch đếm`, trạng thái điều phối và cảnh báo thực tế>.

#### 3. Đánh giá
- <Tổng hợp ngắn gọn tình trạng hệ thống, kho và xử lý sự kiện (nếu có)>.
```

### Form C — Chốt SLA toàn ngày (mốc `00:00`, áp dụng cho ca tối qua ngày mới)

```markdown
### Chốt SLA toàn ngày `<DD/MM/YYYY>` (`00:00 – 23:59`)
- **Tổng hệ thống:** `<tổng GD>` GD — Thành công **`<tỷ lệ%>`** (`<số TC>`) | Thất bại **`<tỷ lệ%>`** (`<số TB>`) *(tăng `+<delta GD> GD` và `+<delta lỗi>` lỗi so với mốc `<HH:MM>`)*.
- **`vina_data`:** `<tổng>` GD — Thành công **`<tỷ lệ%>`** | Thất bại **`<tỷ lệ%>`** (`<số lỗi>` lỗi — `ssmedia`: `<tổng> / <lỗi>` lỗi, `momo`: `<tổng> / <lỗi>` lỗi). Top gói lỗi: ...
- **`sim_inbound`:** `<tổng>` GD — Thành công **`<tỷ lệ%>`** | Thất bại **`<tỷ lệ%>`**.
- **`sim_outbound`:** `<tổng>` GD — Thành công **`<tỷ lệ%>`** | Thất bại **`<tỷ lệ%>`**.
- **Đơn treo (`status=7`):** `<số> GD` (`ssmedia: <x>`, `momo: <y>`).
- **Ghi nhận đầu ngày `<DD/MM>` (`00:00`) (nếu có):** `<số> GD` (...).
- **Đánh giá:** <Đánh giá chốt toàn ngày và tiếp tục theo dõi tới hết ca>.
```

### Form D — Tổng kết kết ca & Bàn giao ca tiếp theo (Activity cuối ca)

```markdown
### Tổng kết kết ca <tên ca> `<DD/MM>` (chốt lúc `<HH:MM DD/MM>`)

#### 1. SLA cuối ca (`<HH:MM DD/MM>`) [& Chốt toàn ngày `<DD/MM/YYYY>` nếu ca qua đêm]
- **Chốt toàn ngày `<DD/MM/YYYY>` (`00:00 – 23:59`):** (hoặc **SLA lũy kế cuối ca** nếu ca ban ngày)
  - **Tổng hệ thống:** ...
  - **`vina_data`:** ...
  - **`sim_inbound`:** ...
  - **`sim_outbound`:** ...
- **Số liệu đầu ngày `<DD/MM>` (`00:00 – <HH:MM>`):** *(chỉ ghi nếu là ca qua đêm có số đầu ngày mới)*
  - ...
  - **Lưu ý (nếu có):** ...

#### 2. Tình trạng kho SIM Inbound cuối ca
- <Ghi rõ số liệu kiểm tra mới nhất hoặc mốc kiểm tra gần nhất đã ghi nhận trong ca — không bịa lần kiểm tra mới nếu chưa kiểm tra lại>.

#### 3. Các đầu việc đang đảm nhận & Bàn giao <tên ca tiếp theo> (`<DD/MM HH:MM – HH:MM>`)
- <Liệt kê chính xác các ticket, sự kiện phát sinh trong ca, hỗ trợ KD và đầu việc tồn đọng bàn giao>.
```

---

## Ví dụ tham khảo chuẩn (từ `#1702` — CHỈ XEM FORMAT, KHÔNG LẤY SỐ LIỆU)

```markdown
1. Bàn giao từ ca trước ([#1697](https://tasks.phuongquan.vn/projects/van-hanh/work_packages/1697/activity) — Ca chính 03/12 07:00 – 18:00)
Tình hình chung: Không phát sinh case khẩn cấp; sim_inbound và sim_outbound duy trì 100,0% thành công, không có đơn treo (status=7: 0 GD), toàn bộ kho ổn định (0 HẾT / 0 THẤP / 0 lệch đếm). Lưu ý theo dõi nhịp lỗi cộng data phía NCC trên vina_data (đỉnh 17h: 18 GD).
sim_outbound (Roam2Go): Ticket BE [#1686](https://tasks.phuongquan.vn/projects/b2b/work_packages/1686/activity) đang ở trạng thái In-Review — tiếp tục theo dõi / chờ BE phản hồi hoàn tất deploy để thông báo lại cho đối tác (CC owner KD).
Đã cập nhật / Tồn đọng khác:
NCC MoMo (đã có phản hồi): NCC MoMo đã phản hồi đồng ý áp dụng rule chốt FAILED khi treo > 6 phút và xác nhận các GD treo (06/11 – 29/11).
Hỗ trợ KD (đang xử lý): Đang hỗ trợ anh Hiển speedtest 1 eSIM; tiếp tục phối hợp cùng anh Hiển xử lý phản ánh gói lỗi sim_inbound với mb khi có cập nhật.
2. SLA thời điểm start ca (18:00 03/12 — mốc chốt 17:51, lũy kế 00:00 – 17:51)
Tổng hệ thống: 4.957 GD — Thành công 96,5% (4.784) | Thất bại 3,5% (173 GD trên hệ thống / 174 GD trên bảng nhóm lỗi) | Đơn treo (status=7): 0 GD.
vina_data: 4.835 GD — Thành công 96,4% | Thất bại 3,6% (173 lỗi — ssmedia: 4.695 / 160 lỗi, momo: 140 / 13 lỗi; Top gói lỗi: MoMo-GT1 83, MD2 22, MD7 22, MD50 13, MoMo-GT7 12).
Nhóm lỗi (174 GD — 98,3% tầng NCC (171), 0,6% tầng WHN (1), 1,1% chưa rõ (2)): NCC lỗi hệ thống cộng data 87 GD (50,0%, đỉnh 17h: 18 GD), TB không đủ điều kiện gói 54 GD (31,0%, đỉnh 13h: 11 GD), TB đang khoá / không hoạt động 15 GD (8,6%), TB không dùng dịch vụ 3G/4G 14 GD (8,0%), Khác 2 GD (1,1%), Không thỏa luật gói (SSMedia) 1 GD (0,6%), Lỗi kết nối / NCC lỗi 5xx (WHN) 1 GD (0,6%).
sim_inbound: 62 GD — Thành công 100,0% | Thất bại 0,0%.
sim_outbound: 60 GD — Thành công 100,0% | Thất bại 0,0%.
3. Tình trạng kho SIM Inbound thời điểm start ca (17:50 03/12)
0 HẾT | 0 THẤP | 0 lệch đếm | 25 kho có ngưỡng.
Toàn bộ kho đối tác ổn định, không có kho dưới ngưỡng, không cần điều phối từ kho nguồn và không có cảnh báo cần báo anh Tuấn (GĐ KT).
4. Kế hoạch / Đầu việc theo dõi trong ca tối 1 03/12 (18:00 – 00:30)
Duy trì giám sát SLA định kỳ 3 nhóm dịch vụ (vina_data, sim_inbound, sim_outbound) — đặc biệt chú ý diễn biến lỗi cộng data phía NCC trên vina_data sau khung 17h — và kiểm tra tình trạng kho sim_inbound (25 kho có ngưỡng); chủ động báo anh Tuấn (GĐ KT) nếu phát sinh kho HẾT / THẤP / lệch đếm.
Tiếp tục hỗ trợ anh Hiển speedtest 1 eSIM và theo dõi tiến độ review/deploy ticket BE [#1686](https://tasks.phuongquan.vn/projects/b2b/work_packages/1686/activity) (sim_outbound / Roam2Go), xử lý các yêu cầu phát sinh từ hộp thư hỗ trợ / nhóm chat vận hành.
Ghi nhận chốt SLA toàn ngày 03/12 vào cuối ca (00:30 04/12) để bàn giao ca đêm.
```
