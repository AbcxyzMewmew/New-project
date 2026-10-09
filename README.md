# Shop Acc Pro - Nền Tảng Thương Mại Điện Tử Bán Tài Khoản Game

Hệ thống web shop bán tài khoản game trực tuyến xây dựng trên nền tảng **Flask**, **SQLAlchemy ORM** và **SQLite**, tích hợp giao diện responsive tối ưu cho game thủ, quy trình kiểm duyệt thanh toán chặt chẽ và cơ chế bảo mật cao cấp.

---

## 📁 Cấu Trúc Dự Án Thực Tế

```text
├── main.py                     # Entrypoint backend Flask: Auth, Giỏ hàng, Checkout, Admin & API
├── templates/                  # Hệ thống giao diện Jinja2
│   ├── base.html               # Layout chuẩn: Header, Navbar, Flash alerts, Footer chính sách
│   ├── home.html               # Trang chủ: Danh sách acc, Bộ lọc game/giá/rank, Thống kê thực tế
│   ├── cart.html               # Giỏ hàng: Kiểm tra tồn kho, cảnh báo giữ chỗ, tổng thanh toán
│   ├── checkout.html           # Thanh toán: Hướng dẫn chuyển khoản, chọn phương thức, ghi chú
│   ├── order_detail.html       # Chi tiết đơn & Bàn giao thông tin tài khoản an toàn sau khi thanh toán
│   ├── dashboard.html          # Bảng điều khiển khách hàng: Thống kê chi tiêu, đơn hàng gần đây
│   ├── history.html            # Lịch sử đơn hàng & lịch sử giao dịch nội bộ
│   ├── login.html              # Đăng nhập hệ thống (CSRF protection)
│   ├── register.html           # Đăng ký tài khoản (Ràng buộc mật khẩu mạnh chuẩn OWASP)
│   ├── admin_dashboard.html    # Bảng điều khiển admin: Duyệt tiền, quản lý kho, quản lý user
│   ├── admin_product_form.html # Form thêm mới / cập nhật tài khoản game & thông tin bàn giao
│   └── error.html              # Trang thông báo lỗi thân thiện UX (400, 403, 404, 500)
├── static/
│   └── styles.css              # Giao diện responsive gaming dark theme, tối ưu mobile & desktop
├── .env.example                # Tệp mẫu cấu hình biến môi trường
├── requirements.txt            # Danh sách thư viện Python (Flask, Flask-SQLAlchemy)
├── test_app.py                 # Bộ kiểm thử tự động toàn diện cho các luồng nghiệp vụ & bảo mật
└── shopacc.sqlite3             # Cơ sở dữ liệu SQLite của ứng dụng
```

---

## 🚀 Hướng Dẫn Cài Đặt & Chạy Ứng Dụng

### 1. Chuẩn bị môi trường
- Yêu cầu Python 3.11 trở lên (khuyến nghị Python 3.11 - 3.14).

### 2. Khởi tạo môi trường ảo và cài đặt thư viện
```bash
# Tạo môi trường ảo
python -m venv .venv

# Kích hoạt môi trường ảo:
# Trên Windows (PowerShell):
.\.venv\Scripts\Activate.ps1
# Trên Linux / macOS:
source .venv/bin/activate

# Cài đặt dependency
pip install -r requirements.txt
```

### 3. Cấu hình biến môi trường
Sao chép tệp `.env.example` thành `.env` hoặc thiết lập các biến môi trường trực tiếp trong hệ thống:

```bash
cp .env.example .env
```

Các biến môi trường quan trọng:
| Biến môi trường | Mặc định (Dev) | Ý nghĩa / Yêu cầu Production |
|---|---|---|
| `SHOPACC_ENV` | `development` | Đặt `production` khi triển khai thật. |
| `SHOPACC_DEBUG` | `0` | Bật `1` để debug ở máy phát triển. Tự động vô hiệu hóa nếu ở production. |
| `SHOPACC_SECRET_KEY` | Development fallback | **Bắt buộc** phải đặt khóa ngẫu nhiên an toàn trong production (> 32 ký tự). |
| `SHOPACC_ADMIN_MANAGEMENT_KEY` | Development fallback | **Bắt buộc** phải thay đổi trong production. Dùng để xác thực thao tác admin nhạy cảm. |
| `SHOPACC_ENABLE_SANDBOX` | `0` | Bật `1` chỉ khi cần test luồng thanh toán demo ở dev. Luôn bị chặn ở production. |
| `SHOPACC_COOKIE_SECURE` | `0` | Bật `1` khi ứng dụng chạy trên giao thức HTTPS/SSL. |
| `SHOPACC_BANK_NAME` | MB Bank | Tên ngân hàng nhận thanh toán hiển thị cho khách. |
| `SHOPACC_BANK_ACCOUNT` | 0987654321 | Số tài khoản ngân hàng của shop. |
| `SHOPACC_BANK_HOLDER` | SHOP ACC PRO | Tên chủ tài khoản ngân hàng. |
| `SHOPACC_HOTLINE` | 0900.123.456 | Kênh hỗ trợ khách hàng (Hotline/Zalo). |
| `SHOPACC_TELEGRAM` | @shopaccpro_support | Kênh hỗ trợ qua Telegram. |

### 4. Khởi chạy ứng dụng
```bash
python main.py
```
Truy cập trình duyệt tại: `http://127.0.0.1:5000`

### 5. Chạy bộ kiểm thử tự động (Unit & Integration Tests)
```bash
python test_app.py
```

---

## 🔒 Cơ Chế Bảo Mật & Quy Trình Thanh Toán

### 1. Quy trình thanh toán minh bạch
- **Chuyển khoản ngân hàng (`bank_transfer`) & Ví điện tử thủ công (`ewallet_manual`):**
  - Khi khách đặt hàng, hệ thống cấp một **Mã đơn hàng** duy nhất (ví dụ: `ORD-XXXXXXXX`).
  - Khách hàng thực hiện chuyển khoản theo thông tin số tài khoản và nội dung chuyển khoản là Mã đơn hàng.
  - Đơn hàng ở trạng thái `awaiting_payment` (chờ thanh toán), giao dịch ở trạng thái `pending`.
  - Quản trị viên đối soát tài khoản ngân hàng và sử dụng **Khóa bảo mật quản trị** để xác nhận đơn hàng đã thanh toán (`mark_paid`).
- **Thanh toán thử nghiệm (`sandbox`):**
  - Chỉ được kích hoạt khi `SHOPACC_ENABLE_SANDBOX=1` ở môi trường phát triển (`SHOPACC_ENV != production`).
  - Nghiêm cấm kích hoạt sandbox ở production để tránh gian lận đơn hàng.

### 2. Chống bán trùng tài khoản (Atomic Concurrency Reservation)
- Khi khách hàng tiến hành checkout, hệ thống thực hiện kiểm tra và cập nhật trạng thái kho nguyên tử (`stock_status = 'reserved'`).
- Nếu có hai khách hàng cùng đặt mua một tài khoản cùng một thời điểm, chỉ một khách hàng tạo đơn thành công; khách hàng còn lại sẽ nhận được thông báo lỗi ngay lập tức và giỏ hàng được hoàn trả an toàn.

### 3. Bảo mật thông tin bàn giao tài khoản game
- Thông tin đăng nhập, mật khẩu và mã OTP bàn giao game (`account_details`) **tuyệt đối không hiển thị** cho người chưa thanh toán hoặc các đơn hàng đang chờ duyệt.
- Chỉ khi đơn hàng đã được admin xác nhận `payment_status = 'paid'` và `status = 'completed'`, thông tin tài khoản mới được giải mã và hiển thị an toàn trong trang chi tiết đơn hàng của người mua.
- Các API công khai (`/api/v1/products`) không bao giờ để lộ trường dữ liệu bàn giao này.

### 4. Kiểm soát chuyển đổi trạng thái đơn hàng (Order State Machine)
- Đơn hàng đã thanh toán thành công (`completed` / `paid`) không thể bị hủy tùy tiện nhằm bảo vệ tính toàn vẹn của kho và quyền lợi người mua.
- Đơn hàng đã hủy (`cancelled`) không thể chuyển ngược thành đã thanh toán vì tài khoản game đã được đưa trở lại kho để phục vụ khách khác.

---

## 📱 Hệ Thống REST API Mở Rộng (`/api/v1/*`)

- `GET /api/v1/health`: Kiểm tra trạng thái máy chủ.
- `GET /api/v1/segments`: Lấy danh sách 5 phân khúc giá.
- `GET /api/v1/products`: Tìm kiếm, phân trang và lọc tài khoản game mở bán.
- `GET /api/v1/products/<id>`: Chi tiết tài khoản game công khai.
- `GET /api/v1/me/orders`: Lấy danh sách đơn hàng của tài khoản đang đăng nhập.
- `GET /api/v1/me/transactions`: Lấy danh sách giao dịch của tài khoản đang đăng nhập.
- `GET /api/v1/admin/overview`: Thống kê tổng quan cho quản trị viên (yêu cầu role admin).
