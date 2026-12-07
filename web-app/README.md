# Web app trực ca

Mở web app trên điện thoại và chọn thao tác.

- **Tạo task trực** kiểm tra đúng ca và tìm task đã có trước khi tạo. Web cung cấp công thức `#ID` để bạn điền vào đúng ô Ticket. Quyền Google Sheets của web là chỉ đọc.
- **Soạn báo cáo đầu ca** nhận báo cáo SLA và kho nếu có. Web tạo bản nháp bốn mục, giữ bàn giao và kế hoạch đã có, sau đó ghi các mục chưa có dữ liệu khi bạn duyệt.
- **Soạn Activity hàng giờ** nhận báo cáo SLA theo dịch vụ của `@anipm_bot`, tra Ticket rồi đối chiếu mốc trước. Bạn xem nháp trước khi duyệt đăng.

Lịch tự động hiện có trên Mac tiếp tục đọc Telegram và đăng các mốc đủ dữ liệu trong ca. Web nhận báo cáo do người dùng dán. Báo cáo chốt ngày và bàn giao cuối ca vẫn theo mẫu riêng.

## Triển khai riêng tư trên Google Apps Script

1. Tạo project Apps Script **độc lập**, dùng tài khoản được phép đọc lịch trực. Thêm `Code.gs`, `DutyWorkflow.gs` và tệp HTML tên `Index` từ thư mục này.
2. Trong Project Settings, bật hiển thị manifest và sao chép nội dung `appsscript.json`. Thêm Script Property `OPENPROJECT_API_TOKEN` bằng token của Duc Tran. Không đưa giá trị token vào mã nguồn. Tab mặc định là `T12-2026`. Có thể đặt Script Property `ROSTER_TAB` khi sang tab lịch khác có cùng bố cục.
3. Chọn **Deploy → New deployment → Web app**. Chọn **Execute as Me** và **Who has access: Only myself**. Xác nhận quyền đọc bảng tính và gọi OpenProject, sau đó mở URL `/exec` trên điện thoại với cùng tài khoản.
4. Dán một báo cáo và kiểm tra bản nháp trước khi thử đăng trên task đúng ca. Web app ghi Activity sau khi bạn bấm duyệt và xác minh lại kết quả trên OpenProject.

Tránh cho lịch trên Mac và web app đăng cùng một mốc đồng thời. Web app khóa các lượt đăng của chính nó và kiểm tra trùng trước khi gửi. Hai chương trình dùng chung OpenProject nhưng không dùng chung khóa.

Kiểm thử cục bộ bằng `node web-app/test.cjs`. Bài kiểm thử mô phỏng Google Sheets và OpenProject. Không dùng token hoặc đăng lên hệ thống thật.
