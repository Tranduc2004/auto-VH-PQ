# Web app trực ca

Mở web app trên điện thoại và chọn thao tác.

- **Tạo task trực** kiểm tra đúng ca và tìm task đã có trước khi tạo. Web tự điền liên kết `#ID` vào ô Ticket trống của ca và đọc lại để kiểm tra. Ô đã có dữ liệu được giữ nguyên.
- **Soạn báo cáo đầu ca** nhận báo cáo SLA và kho nếu có. Web tạo bản nháp bốn mục, giữ bàn giao và kế hoạch đã có, sau đó ghi các mục chưa có dữ liệu khi bạn duyệt.
- **Soạn Activity hàng giờ** nhận báo cáo SLA theo dịch vụ của `@anipm_bot`, tra Ticket rồi đối chiếu mốc trước. Bạn xem nháp trước khi duyệt đăng.

Tác vụ Apps Script `runScheduledDutyTicket` tra ca đang diễn ra theo giờ Việt Nam. Khi ca đứng tên Duc Tran và ô Ticket còn trống, tác vụ tìm lại hoặc tạo task rồi ghi liên kết. Tác vụ chạy trên máy chủ của Google, kể cả khi web và Mac đã tắt.

Lịch tự động hiện có trên Mac tiếp tục đọc Telegram và đăng các mốc đủ dữ liệu trong ca. Web nhận báo cáo do người dùng dán. Báo cáo chốt ngày và bàn giao cuối ca vẫn theo mẫu riêng.

## Nguồn SLA Telegram

Để dùng nút **Lấy SLA từ Telegram**, cấu hình `SLA_SOURCE_URL` và `SLA_SOURCE_TOKEN` trong Script Properties. URL là endpoint HTTPS riêng của AniPmBot hoặc bridge được cấp quyền đọc `VH_PQ`. Dùng token riêng của nguồn SLA.

Endpoint nhận `GET ?date=YYYY-MM-DD&hour=HH:mm` theo giờ Việt Nam với header `Authorization: Bearer …`. Khi có báo cáo đúng mốc, trả JSON gồm `group` (`VH_PQ`), `sender` (`anipm_bot`), `date`, `hour`, `messageId` (ID Telegram dạng số) và `report` (nguyên văn SLA theo dịch vụ). Khi chưa có đúng mốc, trả HTTP 404. Bridge chỉ cung cấp báo cáo từ bot trong nhóm được phép. Nút lấy SLA chỉ điền nội dung cho người trực kiểm tra rồi tạo nháp.

Nút **Gọi bot lấy SLA hiện tại** gọi `POST` cùng endpoint. Bridge chạy trên máy giữ phiên Telegram và dùng `.venv/bin/python -B telegram_reader.py request-sla` để gửi lệnh cố định `pq/sla service` vào `VH_PQ`. Kết quả dùng cùng cấu trúc JSON như GET. Mỗi lần bấm gọi một lệnh. Bridge Mac chạy bằng `.venv/bin/python -B sla_bridge.py --token-file <tệp-khóa>`. Chuyển tiếp HTTPS đến `127.0.0.1:8769/sla`, dùng cùng khóa trong Script Properties. Bridge chỉ trả các dòng số liệu tổng hợp dùng cho bản nháp.

## Triển khai riêng tư trên Google Apps Script

1. Tạo project Apps Script **độc lập**, dùng tài khoản có quyền chỉnh sửa lịch trực. Thêm `Code.gs`, `DutyWorkflow.gs`, `DutyOverview.gs`, `Handover.gs`, `SlaSource.gs` và tệp HTML tên `Index` từ thư mục này.
2. Trong Project Settings, bật hiển thị manifest và sao chép nội dung `appsscript.json`. Thêm Script Property `OPENPROJECT_API_TOKEN` bằng token của Duc Tran. Không đưa giá trị token vào mã nguồn. Tab mặc định là `T12-2026`. Có thể đặt Script Property `ROSTER_TAB` khi sang tab lịch khác có cùng bố cục.
3. Chọn **Deploy → New deployment → Web app**. Chọn **Execute as Me** và **Who has access: Only myself**. Xác nhận quyền đọc và ghi bảng tính và gọi OpenProject, sau đó mở URL `/exec` trên điện thoại với cùng tài khoản.
4. Trong **Kích hoạt**, thêm một kích hoạt cho `runScheduledDutyTicket` với nguồn sự kiện theo thời gian, bộ hẹn giờ theo phút và chu kỳ 5 phút. Chỉ tạo một kích hoạt.
5. Dán một báo cáo và kiểm tra bản nháp trước khi thử đăng trên task đúng ca. Web app ghi Activity sau khi bạn bấm duyệt và xác minh lại kết quả trên OpenProject.

Tránh cho lịch trên Mac và web app đăng cùng một mốc đồng thời. Web app khóa các lượt đăng của chính nó và kiểm tra trùng trước khi gửi. Hai chương trình dùng chung OpenProject nhưng không dùng chung khóa.

Kiểm thử cục bộ bằng `node web-app/test.cjs`. Bài kiểm thử mô phỏng Google Sheets và OpenProject. Không dùng token hoặc đăng lên hệ thống thật.
