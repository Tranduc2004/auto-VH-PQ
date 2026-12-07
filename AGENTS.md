# OpenProject Assistant Workspace Rules

Workspace này dùng để kết nối và ghi nội dung trực tiếp lên OpenProject thông qua `openproject_cli.py` và cấu hình tại `.env`.

## Quy tắc bảo mật (BẮT BUỘC)
- **Bảo vệ bí mật & thông tin xác thực:**
  - Tuyệt đối không đọc, in, ghi log, chụp màn hình hoặc gửi `OPENPROJECT_API_TOKEN`, `TELEGRAM_API_ID`, `TELEGRAM_API_HASH`, file `*.session` (hoặc header `Authorization`) ra khung chat, artifact hay file Markdown/code.
  - Không truyền API token trực tiếp qua tham số dòng lệnh; luôn dùng biến môi trường được nạp từ `.env`.
  - Không commit file `.env` hay `*.session` lên git; giữ quyền truy cập ở mức chỉ chủ sở hữu đọc/ghi (`chmod 600 .env *.session`).
- **Quy tắc bảo mật Telegram (Chỉ-đọc & Đúng phạm vi cho phép):**
  - **Không nhắn tin / Không thao tác ghi lên Telegram:** Tuyệt đối không gửi tin nhắn, không trả lời, không react, không sửa/xóa tin nhắn, không tự gõ lệnh bot thay người dùng trong group hay chat riêng. Mọi hành động nhắn trên Telegram chỉ do chính người dùng thực hiện.
  - **Không xem các phần chưa cho phép:** Chỉ được phép đọc duy nhất group whitelist `TELEGRAM_ALLOWED_GROUP` (`VH_PQ`) thông qua `telegram_reader.py`. Tuyệt đối không xem, liệt kê hoặc truy cập các cuộc trò chuyện cá nhân, `Saved Messages`, tin nhắn `Telegram` (OTP), danh bạ, cài đặt tài khoản, hay các group/channel khác.
  - **Không tự ý làm những việc chưa cho phép:** Không mở rộng quyền, không tự sửa script để bỏ whitelist, không tải các file không phải CSV báo cáo SLA/kho trong `VH_PQ`, và không yêu cầu người dùng gửi mã OTP hay mật khẩu 2FA lên chat (người dùng tự chạy `.venv/bin/python telegram_reader.py login` trong Terminal).
  - **Mặc định lọc bot `@anipm_bot`:** Chỉ dùng `--all-senders` trong `VH_PQ` khi cần đọc thêm ngữ cảnh xử lý sự cố trực ca; không trích xuất nội dung riêng tư không phục vụ báo cáo ca trực.
- **Bảo vệ dữ liệu vận hành:**
  - Không lưu hoặc phát tán dữ liệu nhạy cảm (thông tin cá nhân thuê bao, SĐT khách hàng, mật khẩu/credential hệ thống, token nội bộ) ra ngoài phạm vi xử lý hoặc vào file skill/template.
  - Chỉ thao tác trong phạm vi project/task được giao; không tự ý thay đổi cấu hình hệ thống, phân quyền hay dữ liệu của người dùng khác.

## Quy tắc lịch trực Google Sheets (BẮT BUỘC)

- Chỉ đọc lịch trực để xác định ca đứng tên `Duc Tran` ở dòng Người trực và lấy ticket. Dòng Người back-up không kích hoạt tự động hóa.
- Ngoại lệ duy nhất: Khi Duc Tran báo đã tạo một task trực, xác định đúng một task và một ca, kiểm tra task thuộc dự án Vận Hành và do Duc Tran tạo, rồi điền liên kết hiển thị dạng `#ID` vào đúng ô Ticket còn trống. Nếu không xác định được duy nhất task hoặc ca, hỏi lại. Nếu ô đã có dữ liệu, giữ nguyên. Đọc lại ô sau khi ghi. Không ghi ở ô khác, không xóa hoặc ghi đè dữ liệu.
- Với lời nhắn đã tạo task, chạy `.venv/bin/python -B oncall_automation.py --register [ID]` để lấy ô và công thức `HYPERLINK` đã kiểm tra. Nếu người dùng chỉ định ca khác giờ hiện tại, dùng `--at YYYY-MM-DDTHH:MM` theo giờ Việt Nam. Ghi công thức vào đúng ô và xác minh nhãn `#ID` cùng địa chỉ OpenProject.
- Sau khi xác minh ô Ticket, chạy `.venv/bin/python -B draft_opening.py` (dùng cùng `--at` nếu đã chọn ca khác) để đưa bản nháp mô tả đầu ca theo bốn mục chuẩn vào chat. Chỉ dùng `--handover-task ID` nếu đã xác nhận đúng task ca trước. Báo rõ dữ liệu còn thiếu và chỉ ghi bản nháp vào OpenProject khi Duc Tran yêu cầu.
- Lịch tự động chỉ đăng Activity SLA hàng giờ trong ca đứng tên Duc Tran khi ô Ticket xác định được ID OpenProject của task ca đó. Dùng số liệu do bot cung cấp, kiểm tra tác giả và Activity cùng mốc trước khi đăng, rồi đọc lại Activity để xác nhận. Mốc chốt ngày và kết ca theo mẫu riêng.

## Quy tắc quyền sở hữu Task (BẮT BUỘC)
- **TUYỆT ĐỐI KHÔNG sửa, xóa hay thêm nội dung (description, status, comment/activity) vào các task của người khác.**
- Chỉ được phép **đọc** (`get`, `list`) task của người khác (ví dụ đọc task ca trước để lấy dữ liệu "Bàn giao từ ca trước").
- Trước khi `update` hoặc `comment` bất kỳ task nào, phải kiểm tra trường `author` qua `python3 openproject_cli.py get <id>` để chắc chắn đó là task của chính bạn (`Duc Tran`), đồng thời `openproject_cli.py` đã tích hợp chốt chặn mặc định từ chối ghi vào task của tác giả khác.
- Không hỗ trợ và không thực hiện hành vi xóa task trên OpenProject.

## Quy tắc thao tác OpenProject
1. **TUYỆT ĐỐI KHÔNG BỊA DỮ LIỆU:** Mọi con số (số giao dịch, tỷ lệ %, số lỗi, số kho, giờ chốt, mã ticket, tên người/đối tác, trạng thái) khi viết báo cáo hoặc cập nhật lên OpenProject **bắt buộc phải lấy từ dữ liệu người dùng cung cấp hoặc đọc trực tiếp từ OpenProject** (`python3 openproject_cli.py get <id> --comments`). Không tự suy diễn, ước lượng, làm tròn trái với số gốc hay lấy nhầm số liệu từ ví dụ mẫu. Nếu thiếu dữ liệu cho mục nào, hãy hỏi lại người dùng trước khi ghi hoặc đánh dấu rõ phần còn thiếu.
2. Khi người dùng yêu cầu tạo task, cập nhật mô tả task hoặc viết comment lên OpenProject, hãy kích hoạt skill `openproject` (`.agents/skills/openproject/SKILL.md`) và sử dụng `python3 openproject_cli.py`.
3. Nếu `.env` chưa có `OPENPROJECT_URL` hoặc `OPENPROJECT_API_TOKEN`, hãy hướng dẫn người dùng điền vào `.env` trước.
4. Trước khi ghi đè mô tả (`update --description`) của một task đã có, luôn đọc task bằng `python3 openproject_cli.py get <id>` để tránh làm mất nội dung cũ; ưu tiên `--append-description` hoặc `comment` nếu người dùng muốn bổ sung nhật ký trực.
5. Khi viết báo cáo trực ca (mô tả task 4 mục hoặc Activity hàng giờ / chốt ngày / kết ca), tuân theo các form chuẩn tại `.agents/skills/openproject/references/oncall-template.md` và định dạng Markdown rõ ràng (dùng backtick `` `...` `` cho tên dịch vụ, chỉ số, trạng thái, mã gói). Trước khi post Activity hàng giờ, luôn chạy `python3 openproject_cli.py get <id> --comments` để tính đúng phần chênh lệch so với mốc trước đó.
6. Sau khi thực hiện xong, trả lời ngắn gọn kèm ID task, tiêu đề và trạng thái đã cập nhật.
