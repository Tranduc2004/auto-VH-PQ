# OpenProject Assistant

Môi trường kết nối Antigravity với **OpenProject (API v3)** để bạn có thể chat trực tiếp với trợ lý AI và ghi/cập nhật task, báo cáo ca trực hoặc comment lên OpenProject.

## Bước 1: Lấy API Token trên OpenProject
1. Đăng nhập vào trang OpenProject của bạn.
2. Bấm vào **Avatar** ở góc trên bên phải $\rightarrow$ chọn **My account**.
3. Chọn mục **Access tokens** ở menu bên trái.
4. Nhấn **+ API token**, đặt tên (ví dụ `Antigravity`) và sao chép token vừa tạo.

## Bước 2: Dán cấu hình vào file `.env`
Mở file `.env` trong thư mục này và điền:
- `OPENPROJECT_URL`: đường dẫn OpenProject (ví dụ `https://openproject.congty.com`)
- `OPENPROJECT_API_TOKEN`: API token vừa sao chép
- `OPENPROJECT_DEFAULT_PROJECT`: *(tuỳ chọn)* ID hoặc tên định danh (slug) của project bạn thường dùng khi trực
- `OPENPROJECT_DEFAULT_TYPE`: *(tuỳ chọn)* loại work package mặc định (ví dụ `Task`)

## Bước 3: Mở thư mục này làm Workspace
Trong Antigravity, hãy mở thư mục `/Users/khanhhuyenvu/.gemini/antigravity/scratch/openproject-assistant` làm **Active Workspace** để các rule (`AGENTS.md`) và skill (`openproject`) tự động kích hoạt.

## Bước 4: Kiểm tra kết nối
Bạn có thể chạy thử trong terminal hoặc nhờ tôi chạy giúp sau khi đã điền `.env`:

```bash
python3 openproject_cli.py whoami
python3 openproject_cli.py projects
```

## Ví dụ cách dùng khi trực
Sau khi cấu hình xong, bạn chỉ cần chat tự nhiên, ví dụ:
- *"Kiểm tra giúp tôi danh sách project và các task đang mở."*
- *"Tạo task mới trong project trực với nội dung: lỗi timeout API lúc 09:15, đã restart pod và theo dõi thêm."*
- *"Viết thêm cập nhật này vào mô tả / comment của task #1234: ..."*
