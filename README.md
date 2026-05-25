# Shop Acc Pro

Web app shop acc game dùng Flask + SQLAlchemy ORM + SQLite, có:

- `/register` cho khách hàng
- Đăng nhập admin
- Quản lý acc theo 5 phân khúc giá
- Quản lý chi tiết trong admin: users, orders, transactions, products
- Admin tạo user trực tiếp trong dashboard
- Khóa bảo mật quản trị cho các thao tác admin nhạy cảm
- Giỏ hàng và checkout
- Giao dịch thanh toán nội bộ
- Lịch sử đơn hàng và lịch sử giao dịch
- Dashboard admin để xác nhận thanh toán và quản lý sản phẩm
- Search và lọc sản phẩm cho người dùng
- API `/api/v1/*` để mở rộng mobile/React
- Trang lỗi 400/403/404/500 thân thiện UX

## Cấu trúc chính

- `main.py`: backend Flask + SQLAlchemy ORM, auth, orders, transactions, admin, API
- `templates/`: giao diện server-side
- `static/styles.css`: style chung cho toàn bộ web
- `requirements.txt`: dependency Python

## Cách chạy

1. Cài Python 3.11 hoặc mới hơn.
2. Cài dependency:

```bash
pip install -r requirements.txt
```

3. Chạy ứng dụng:

```bash
python main.py
```

4. Mở trình duyệt tại `http://127.0.0.1:5000`

## Tài khoản admin mặc định

- Admin:
  - Email: `owner@shopacc.local`
  - Mật khẩu: `Owner@2026!`

Bạn có thể đổi tài khoản seed admin bằng biến môi trường:

- `SHOPACC_ADMIN_NAME`
- `SHOPACC_ADMIN_EMAIL`
- `SHOPACC_ADMIN_PASSWORD`

## Chế độ debug

- Mặc định app chạy với `debug=False` để an toàn.
- Muốn bật debug ở local, set biến môi trường:
  - `SHOPACC_DEBUG=1`

## Khóa bảo mật quản trị

- Khóa mặc định: `ManageKey@2026!`
- Biến môi trường để đổi khóa: `SHOPACC_ADMIN_MANAGEMENT_KEY`
- Khóa này dùng cho thao tác quản trị nhạy cảm:
  - tạo user
  - reset mật khẩu user
  - xác nhận hoặc hủy thanh toán đơn
  - thêm/sửa/xóa sản phẩm

## API cho mobile/React

- `GET /api/v1/health`
- `GET /api/v1/segments`
- `GET /api/v1/products`
- `GET /api/v1/products/<id>`
- `GET /api/v1/me/orders` (cần đăng nhập)
- `GET /api/v1/me/transactions` (cần đăng nhập)
- `GET /api/v1/admin/overview` (cần admin)

## Ghi chú quan trọng

- Phần thanh toán hiện là luồng nội bộ gồm:
  - `bank_transfer`: tạo giao dịch chờ admin xác nhận
  - `ewallet_manual`: tạo giao dịch chờ admin xác nhận
  - `sandbox`: thanh toán demo tức thì để test web
- Đây chưa phải tích hợp cổng thanh toán thật như VNPay, Momo hoặc ZaloPay.
- Database được tạo tự động trong file `shopacc.sqlite3` ở lần chạy đầu tiên.
- Trước khi deploy thật, hãy đổi `SHOPACC_SECRET_KEY` và đổi tài khoản admin seed.
- Validate tài khoản đã được siết chặt:
  - Email đúng định dạng hợp lệ
  - Mật khẩu tối thiểu 8 ký tự, có chữ hoa, chữ thường, số, ký tự đặc biệt
