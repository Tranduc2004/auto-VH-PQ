---
name: openproject
description: >-
  Kết nối OpenProject API v3 qua openproject_cli.py để kiểm tra kết nối, liệt kê project/task,
  tạo task mới, cập nhật mô tả và thêm comment khi trực hoặc làm việc với OpenProject.
---

# OpenProject Workflow Skill

Sử dụng `openproject_cli.py` (nằm ở thư mục gốc workspace) để thao tác với OpenProject dựa trên cấu hình trong `.env`.

> [!NOTE]
> Lệnh gọi HTTP ra ngoài OpenProject có thể bị sandbox chặn mạng ở lần chạy đầu; nếu gặp lỗi kết nối do sandbox, chạy lại lệnh đó với `BypassSandbox: true` (hoặc xin quyền người dùng).

> [!CAUTION]
> **Quy tắc cốt lõi — KHÔNG BỊA DỮ LIỆU, KHÔNG SỬA TASK NGƯỜI KHÁC & BẢO MẬT:**
> - **Không bịa dữ liệu:** Chỉ ghi đúng các số liệu, mốc thời gian, tên gói, mã ticket, tên người và nhận xét có trong **tin nhắn/ảnh người dùng cung cấp** hoặc **dữ liệu đọc trực tiếp từ OpenProject** (`get <ID> --comments`). Không tự suy diễn số còn thiếu và không copy số mẫu từ file tham khảo vào báo cáo thật. Nếu thiếu thông tin, hãy hỏi lại người dùng trước khi ghi.
> - **Không sửa, xóa hay thêm nội dung vào task của người khác:** Chỉ được phép **đọc** (`get`, `list`) task của người khác (như task bàn giao ca trước). Chỉ được `update` / `comment` trên task do chính bạn tạo (`author` khớp `whoami`); CLI đã khóa chặn mặc định nếu `author` khác tài khoản hiện tại.
> - **Bảo mật & Phạm vi cho phép:**
  - Không bao giờ đọc/in `OPENPROJECT_API_TOKEN`, `TELEGRAM_API_ID`, `TELEGRAM_API_HASH`, nội dung `*.session` hay header `Authorization` ra chat/log/file; không truyền token qua tham số CLI; không yêu cầu OTP/2FA Telegram qua chat.
  - **Telegram chỉ-đọc & đúng whitelist:** Tuyệt đối **không gửi/sửa/xóa/react tin nhắn** lên Telegram; **không xem, không liệt kê chat cá nhân, `Saved Messages`, tin OTP, danh bạ hay group khác** ngoài `TELEGRAM_ALLOWED_GROUP` (`VH_PQ`); không tự sửa whitelist và không làm bất kỳ thao tác nào ngoài phạm vi được cho phép.
  - Không phát tán thông tin thuê bao/khách hàng hay credential nội bộ ra ngoài task vận hành liên quan.

## 0.1. Đọc số liệu từ Telegram (`VH_PQ` / `@anipm_bot`)

Sử dụng `telegram_reader.py` (chạy bằng `.venv/bin/python`) ở chế độ **chỉ-đọc, khóa cứng whitelist `VH_PQ`**:

```bash
.venv/bin/python telegram_reader.py check
.venv/bin/python telegram_reader.py read --limit 15
.venv/bin/python telegram_reader.py read --limit 15 --all-senders
.venv/bin/python telegram_reader.py download-csv --limit 3
```

Nếu `check` báo `sessionExists: false` hoặc `authorized: false`, hướng dẫn người dùng tự chạy lệnh sau **một lần** trong Terminal trên Mac (không gửi mã OTP vào chat):
```bash
cd /Users/khanhhuyenvu/.gemini/antigravity/scratch/openproject-assistant && .venv/bin/python telegram_reader.py login
```

## 0. Mẫu báo cáo trực ca & Activity hàng giờ

Khi người dùng yêu cầu viết báo cáo mở ca, cập nhật hàng giờ hoặc chốt kết ca (thường thuộc project `van-hanh`), đọc và bám sát cấu trúc tại [references/oncall-template.md](./references/oncall-template.md):

### A. Mô tả task lúc start ca (4 mục)
1. **Bàn giao từ ca trước** (có thể chạy `python3 openproject_cli.py get <ID_ca_trước> --comments` để lấy đúng thông tin bàn giao nếu người dùng chỉ đưa ID task).
2. **SLA thời điểm start ca** (tổng hệ thống, `vina_data`, nhóm lỗi, `sim_inbound`, `sim_outbound`).
3. **Tình trạng kho SIM Inbound thời điểm start ca** (`HẾT` / `THẤP` / `lệch đếm` / tổng kho có ngưỡng).
4. **Kế hoạch / Đầu việc theo dõi trong ca**.

### B. Activity (comment) hàng giờ & kết ca (`python3 openproject_cli.py comment <ID>`)
Mỗi giờ trong ca trực có 1 Activity theo 4 form trong [references/oncall-template.md](./references/oncall-template.md):
- **Form A (hàng giờ gọn):** Cập nhật SLA 3 nhóm dịch vụ + đơn treo + đánh giá (không tự thêm mục kho nếu chưa kiểm kho ở mốc này).
- **Form B (có kiểm kho / sự kiện phát sinh):** Chia 3 phần (`1. Tình trạng SLA 3 nhóm dịch vụ`, `2. Tình trạng kho SIM Inbound`, `3. Đánh giá`).
- **Form C (mốc `00:00` ca tối):** `Chốt SLA toàn ngày DD/MM/YYYY (00:00 – 23:59)` + ghi nhận đầu ngày mới nếu có.
- **Form D (cuối ca):** `Tổng kết kết ca ...` (SLA cuối ca, tình trạng kho cuối ca theo mốc thật đã kiểm tra, các đầu việc & bàn giao ca tiếp theo).

**Quy trình bắt buộc trước khi post Activity:**
1. Chạy `python3 openproject_cli.py get <ID> --comments` để lấy số liệu mốc trước đó trong chính task đang trực.
2. Tính chính xác phần chênh lệch *(tăng `+X GD` và `+Y` lỗi so với mốc `HH:MM`)* từ số liệu thật vừa đọc — tuyệt đối không đoán mò.
3. Định dạng Markdown theo chuẩn OpenProject: dùng backtick (`` `...` ``) cho tên dịch vụ (`vina_data`, `sim_inbound`, `sim_outbound`), thông số (`status=7: 0 GD`, `100,0%`), tên gói (`MoMo-GT1`), và link ticket dạng `[#<ID>](https://tasks.phuongquan.vn/projects/<project>/work_packages/<ID>/activity)`.

## 1. Kiểm tra kết nối & khám phá project

```bash
python3 openproject_cli.py whoami
python3 openproject_cli.py projects
python3 openproject_cli.py types
python3 openproject_cli.py statuses
```

## 2. Tìm và đọc task hiện có

```bash
python3 openproject_cli.py list --limit 20
python3 openproject_cli.py list --search "từ khoá"
python3 openproject_cli.py get <ID> --comments
```

## 3. Tạo task mới

Dùng `--project` (hoặc để trống nếu đã đặt `OPENPROJECT_DEFAULT_PROJECT` trong `.env`). Với nội dung dài nhiều dòng, truyền qua `--description-file -` (stdin) để tránh lỗi escape shell:

```bash
python3 openproject_cli.py create \
  --subject "Trực ca: Xử lý cảnh báo ..." \
  --type "Task" \
  --description-file - <<'EOF'
### Tóm tắt
- Thời gian phát hiện: ...
- Ảnh hưởng: ...

### Hướng xử lý
- ...
EOF
```

## 4. Cập nhật nội dung hoặc nối thêm nhật ký vào task đã có

- **Nối thêm vào cuối mô tả hiện tại** (khuyên dùng khi trực ca):
  ```bash
  python3 openproject_cli.py update <ID> --append-description "## Cập nhật ca trực\n- Đã kiểm tra log..."
  ```
- **Ghi đè toàn bộ mô tả / đổi trạng thái / phần trăm:**
  ```bash
  python3 openproject_cli.py update <ID> --status "In progress" --percentage 50
  ```

## 5. Thêm comment (activity) vào task

```bash
python3 openproject_cli.py comment <ID> --file - <<'EOF'
Đã xử lý xong sự cố lúc 09:30, dịch vụ hoạt động bình thường.
EOF
```
