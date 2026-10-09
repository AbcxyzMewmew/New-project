import os
import re
import secrets
import uuid
from datetime import datetime
from functools import wraps

from flask import (
    Flask,
    abort,
    flash,
    g,
    jsonify,
    redirect,
    render_template,
    request,
    session,
    url_for,
)
from flask_sqlalchemy import SQLAlchemy
from sqlalchemy import CheckConstraint, func, or_
from sqlalchemy.exc import SQLAlchemyError
from werkzeug.exceptions import HTTPException
from werkzeug.security import check_password_hash, generate_password_hash


BASE_DIR = os.path.abspath(os.path.dirname(__file__))
DATABASE_PATH = os.path.join(BASE_DIR, "shopacc.sqlite3")
DEFAULT_SECRET = "change-this-secret-before-deploy"

ENV = os.environ.get("FLASK_ENV", os.environ.get("SHOPACC_ENV", "development")).strip().lower()
IS_PROD = ENV in {"production", "prod"}
DEBUG = (
    os.environ.get("SHOPACC_DEBUG", "0").strip().lower() in {"1", "true", "yes", "on"}
    and not IS_PROD
)

raw_secret = os.environ.get("SHOPACC_SECRET_KEY", "").strip()
raw_mgmt_key = os.environ.get("SHOPACC_ADMIN_MANAGEMENT_KEY", "").strip()
raw_admin_pwd = os.environ.get("SHOPACC_ADMIN_PASSWORD", "").strip()

if IS_PROD:
    if not raw_secret or raw_secret == DEFAULT_SECRET:
        raise RuntimeError(
            "Lỗi bảo mật nghiêm ngặt: Biến môi trường SHOPACC_SECRET_KEY bắt buộc phải được thiết lập bằng khóa an toàn trong môi trường production."
        )
    if not raw_mgmt_key or raw_mgmt_key == "ManageKey@2026!":
        raise RuntimeError(
            "Lỗi bảo mật nghiêm ngặt: Biến môi trường SHOPACC_ADMIN_MANAGEMENT_KEY bắt buộc phải được thay đổi trong môi trường production."
        )
    if raw_admin_pwd and raw_admin_pwd == "Owner@2026!":
        raise RuntimeError(
            "Lỗi bảo mật nghiêm ngặt: Không được sử dụng mật khẩu admin mặc định trong môi trường production."
        )

SECRET_KEY = raw_secret or DEFAULT_SECRET
ADMIN_MANAGEMENT_KEY = raw_mgmt_key or "ManageKey@2026!"
ADMIN_SEED_PASSWORD = raw_admin_pwd or "Owner@2026!"
ADMIN_SEED_NAME = os.environ.get("SHOPACC_ADMIN_NAME", "Shop Owner").strip()
ADMIN_SEED_EMAIL = os.environ.get("SHOPACC_ADMIN_EMAIL", "owner@shopacc.local").strip().lower()

ENABLE_SANDBOX_PAYMENT = (
    os.environ.get("SHOPACC_ENABLE_SANDBOX", "0").strip().lower() in {"1", "true", "yes", "on"}
    and not IS_PROD
)

SEGMENTS = [
    {
        "id": "under-1m",
        "label": "Dưới 1 triệu",
        "short": "Starter",
        "description": "Dành cho khách cần acc giá tốt, vào game nhanh và dễ chốt.",
    },
    {
        "id": "1m-3m",
        "label": "1 đến 3 triệu",
        "short": "Balance",
        "description": "Nhóm bán tốt nhất, cân bằng giữa skin, rank và độ đẹp của tài khoản.",
    },
    {
        "id": "3m-5m",
        "label": "3 đến 5 triệu",
        "short": "Advance",
        "description": "Phân khúc cho khách có ngân sách khá và muốn acc nổi bật hơn.",
    },
    {
        "id": "5m-10m",
        "label": "5 đến 10 triệu",
        "short": "Elite",
        "description": "Phân khúc cao cấp cho khách muốn trải nghiệm mạnh và ít phải nâng thêm.",
    },
    {
        "id": "vip-10m-plus",
        "label": "VIP trên 10 triệu",
        "short": "VIP",
        "description": "Acc giá trị cao, hiếm, hợp khách sưu tầm hoặc đầu tư lâu dài.",
    },
]

SEGMENT_LOOKUP = {segment["id"]: segment for segment in SEGMENTS}

BASE_PAYMENT_METHODS = {
    "bank_transfer": {
        "label": "Chuyển khoản ngân hàng",
        "description": "Khách tạo đơn, chuyển khoản thủ công và admin xác nhận thanh toán.",
        "instant": False,
    },
    "ewallet_manual": {
        "label": "Ví điện tử thủ công (Momo / ZaloPay)",
        "description": "Tạo giao dịch chờ duyệt, chuyển tiền qua Momo hoặc ZaloPay theo mã đơn hàng.",
        "instant": False,
    },
}

if ENABLE_SANDBOX_PAYMENT:
    BASE_PAYMENT_METHODS["sandbox"] = {
        "label": "Thanh toán demo tức thì (Sandbox)",
        "description": "Môi trường test dev: Giả lập thanh toán thành công tức thì để kiểm tra luồng mua acc.",
        "instant": True,
    }

PAYMENT_METHODS = BASE_PAYMENT_METHODS

PRODUCT_STYLES = [
    "linear-gradient(135deg, rgba(60,160,255,0.72), rgba(98,243,200,0.26))",
    "linear-gradient(135deg, rgba(98,243,200,0.66), rgba(255,190,92,0.22))",
    "linear-gradient(135deg, rgba(255,190,92,0.55), rgba(60,160,255,0.28))",
    "linear-gradient(135deg, rgba(255,120,136,0.7), rgba(255,190,92,0.24))",
    "linear-gradient(135deg, rgba(190,160,255,0.76), rgba(255,120,136,0.28))",
]

SEED_PRODUCTS = [
    {
        "title": "Liên Quân Mobile Tinh Anh",
        "game": "Liên Quân",
        "description": "Acc vào rank tốt, tướng meta đầy đủ, phù hợp khách mua nhanh.",
        "price": 890000,
        "segment": "under-1m",
        "rank_label": "Cao Thủ",
        "skins": 36,
        "server_name": "Việt Nam",
        "security_info": "Đổi liên kết ngay",
        "featured": 1,
        "visual_style": PRODUCT_STYLES[0],
    },
    {
        "title": "Free Fire Leo Rank Nhanh",
        "game": "Free Fire",
        "description": "Acc ổn định để chiến rank, có sẵn vật phẩm cơ bản và OTP bàn giao.",
        "price": 650000,
        "segment": "under-1m",
        "rank_label": "Huyền Thoại",
        "skins": 22,
        "server_name": "Việt Nam",
        "security_info": "Có OTP bàn giao",
        "featured": 0,
        "visual_style": PRODUCT_STYLES[1],
    },
    {
        "title": "Genshin AR58 Nhiều 5 Sao",
        "game": "Genshin",
        "description": "Build sẵn đội hình mạnh, tài nguyên còn nhiều và email trắng.",
        "price": 2400000,
        "segment": "1m-3m",
        "rank_label": "AR58",
        "skins": 14,
        "server_name": "Asia",
        "security_info": "Email trắng",
        "featured": 1,
        "visual_style": PRODUCT_STYLES[2],
    },
    {
        "title": "FC Online Team Color Đẹp",
        "game": "FC Online",
        "description": "Đội hình đá rank ổn, BP và vật phẩm còn sẵn, dễ bán ở phân khúc phổ thông.",
        "price": 1750000,
        "segment": "1m-3m",
        "rank_label": "Siêu Sao",
        "skins": 0,
        "server_name": "VN",
        "security_info": "Đổi SĐT sau nhận",
        "featured": 0,
        "visual_style": PRODUCT_STYLES[0],
    },
    {
        "title": "Valorant Full Skin Tầm Trung",
        "game": "Valorant",
        "description": "Có nhiều bundle đẹp, hợp khách thích sưu tập vừa tầm và chơi rank lâu dài.",
        "price": 4600000,
        "segment": "3m-5m",
        "rank_label": "Ascendant",
        "skins": 31,
        "server_name": "APAC",
        "security_info": "Mail trắng full quyền",
        "featured": 1,
        "visual_style": PRODUCT_STYLES[3],
    },
    {
        "title": "PUBG Mobile Glacier Nâng Cấp",
        "game": "PUBG Mobile",
        "description": "Có súng nâng cấp và outfit hiếm để bán nổi bật ở nhóm khách trung cấp.",
        "price": 3900000,
        "segment": "3m-5m",
        "rank_label": "Ace",
        "skins": 28,
        "server_name": "Asia",
        "security_info": "Liên kết sạch",
        "featured": 0,
        "visual_style": PRODUCT_STYLES[1],
    },
    {
        "title": "Liên Minh Huyền Thoại Kho Skin Lớn",
        "game": "LMHT",
        "description": "Kho skin lớn, nhiều biểu tượng cũ và điểm nhấn sưu tầm rất rõ.",
        "price": 7900000,
        "segment": "5m-10m",
        "rank_label": "Kim Cương",
        "skins": 182,
        "server_name": "VN",
        "security_info": "Bàn giao đầy đủ",
        "featured": 1,
        "visual_style": PRODUCT_STYLES[2],
    },
    {
        "title": "Naraka Rank Cao Acc Đẹp",
        "game": "Naraka",
        "description": "Acc niche nhưng đẹp, hợp khách muốn đầu tư sẵn để chơi ngay.",
        "price": 5600000,
        "segment": "5m-10m",
        "rank_label": "Solar",
        "skins": 19,
        "server_name": "SEA",
        "security_info": "Email đổi được",
        "featured": 0,
        "visual_style": PRODUCT_STYLES[4],
    },
    {
        "title": "Valorant Immortal Full Knife Collection",
        "game": "Valorant",
        "description": "Dòng acc VIP cho khách muốn full trải nghiệm skin cao cấp và rank đẹp.",
        "price": 12800000,
        "segment": "vip-10m-plus",
        "rank_label": "Immortal",
        "skins": 57,
        "server_name": "APAC",
        "security_info": "Mail trắng + lịch sử sạch",
        "featured": 1,
        "visual_style": PRODUCT_STYLES[4],
    },
    {
        "title": "Genshin Whale 5 Sao Cung Mệnh Cao",
        "game": "Genshin",
        "description": "Acc siêu vip, nhiều nhân vật giới hạn và vũ khí trấn phái để sưu tầm.",
        "price": 18400000,
        "segment": "vip-10m-plus",
        "rank_label": "AR60",
        "skins": 23,
        "server_name": "Asia",
        "security_info": "Email trắng full info",
        "featured": 1,
        "visual_style": PRODUCT_STYLES[2],
    },
]

VALID_ORDER_STATUS = {"awaiting_payment", "completed", "cancelled"}
VALID_PAYMENT_STATUS = {"pending", "paid", "cancelled"}
VALID_STOCK_STATUS = {"available", "reserved", "sold"}
VALID_USER_ROLE = {"admin", "customer"}
VALID_PRODUCT_SORT = {"featured", "price_asc", "price_desc", "newest"}

EMAIL_REGEX = re.compile(r"^[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}$")

ERROR_TITLES = {
    400: "Yêu Cầu Không Hợp Lệ",
    403: "Bạn Không Có Quyền Truy Cập",
    404: "Không Tìm Thấy Nội Dung",
    500: "Hệ Thống Đang Gặp Sự Cố",
}

app = Flask(__name__)
app.config["SECRET_KEY"] = SECRET_KEY
app.config["SQLALCHEMY_DATABASE_URI"] = f"sqlite:///{DATABASE_PATH}"
app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = False
app.config["DEBUG"] = DEBUG

# Cookie security settings
app.config["SESSION_COOKIE_HTTPONLY"] = True
app.config["SESSION_COOKIE_SAMESITE"] = "Lax"
app.config["SESSION_COOKIE_SECURE"] = (
    os.environ.get("SHOPACC_COOKIE_SECURE", "1" if IS_PROD else "0").strip().lower()
    in {"1", "true", "yes", "on"}
)
app.config["PERMANENT_SESSION_LIFETIME"] = 86400 * 7

# Shop runtime configuration from environment variables
app.config["SHOPACC_BANK_NAME"] = os.environ.get("SHOPACC_BANK_NAME", "MB Bank (Ngân hàng Quân Đội)")
app.config["SHOPACC_BANK_ACCOUNT"] = os.environ.get("SHOPACC_BANK_ACCOUNT", "0987654321")
app.config["SHOPACC_BANK_HOLDER"] = os.environ.get("SHOPACC_BANK_HOLDER", "SHOP ACC PRO")
app.config["SHOPACC_HOTLINE"] = os.environ.get("SHOPACC_HOTLINE", "0900.123.456")
app.config["SHOPACC_TELEGRAM"] = os.environ.get("SHOPACC_TELEGRAM", "@shopaccpro_support")
app.config["SHOPACC_ENABLE_SANDBOX"] = ENABLE_SANDBOX_PAYMENT
app.config["SHOPACC_IS_PROD"] = IS_PROD

db = SQLAlchemy(app)


class User(db.Model):
    __tablename__ = "users"
    __table_args__ = (CheckConstraint("role IN ('admin', 'customer')", name="ck_users_role"),)

    id = db.Column(db.Integer, primary_key=True)
    full_name = db.Column(db.String(120), nullable=False)
    email = db.Column(db.String(320), nullable=False, unique=True, index=True)
    password_hash = db.Column(db.String(255), nullable=False)
    role = db.Column(db.String(20), nullable=False)
    created_at = db.Column(db.DateTime, nullable=False, server_default=func.current_timestamp())

    orders = db.relationship("Order", back_populates="user", lazy="dynamic")
    transactions = db.relationship("Transaction", back_populates="user", lazy="dynamic")


class Product(db.Model):
    __tablename__ = "products"
    __table_args__ = (
        CheckConstraint(
            "stock_status IN ('available', 'reserved', 'sold')",
            name="ck_products_stock_status",
        ),
    )

    id = db.Column(db.Integer, primary_key=True)
    title = db.Column(db.String(255), nullable=False)
    game = db.Column(db.String(120), nullable=False)
    description = db.Column(db.Text, nullable=False)
    price = db.Column(db.Integer, nullable=False)
    segment = db.Column(db.String(64), nullable=False, index=True)
    rank_label = db.Column(db.String(120), nullable=False)
    skins = db.Column(db.Integer, nullable=False, default=0)
    server_name = db.Column(db.String(120), nullable=False)
    security_info = db.Column(db.String(255), nullable=False)
    stock_status = db.Column(db.String(20), nullable=False, default="available", index=True)
    featured = db.Column(db.Integer, nullable=False, default=0)
    visual_style = db.Column(db.Text, nullable=False)
    account_details = db.Column(db.Text, nullable=True, default="")
    created_at = db.Column(db.DateTime, nullable=False, server_default=func.current_timestamp())
    updated_at = db.Column(db.DateTime, nullable=False, server_default=func.current_timestamp())

    order_items = db.relationship("OrderItem", back_populates="product", lazy="dynamic")


class Order(db.Model):
    __tablename__ = "orders"
    __table_args__ = (
        CheckConstraint(
            "status IN ('awaiting_payment', 'completed', 'cancelled')",
            name="ck_orders_status",
        ),
        CheckConstraint(
            "payment_status IN ('pending', 'paid', 'cancelled')",
            name="ck_orders_payment_status",
        ),
    )

    id = db.Column(db.Integer, primary_key=True)
    order_code = db.Column(db.String(40), nullable=False, unique=True, index=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False, index=True)
    total_amount = db.Column(db.Integer, nullable=False)
    status = db.Column(db.String(20), nullable=False)
    payment_status = db.Column(db.String(20), nullable=False)
    payment_method = db.Column(db.String(50), nullable=False)
    buyer_note = db.Column(db.Text)
    created_at = db.Column(db.DateTime, nullable=False, server_default=func.current_timestamp())
    updated_at = db.Column(db.DateTime, nullable=False, server_default=func.current_timestamp())

    user = db.relationship("User", back_populates="orders")
    items = db.relationship("OrderItem", back_populates="order", cascade="all, delete-orphan")
    transactions = db.relationship("Transaction", back_populates="order", cascade="all, delete-orphan")


class OrderItem(db.Model):
    __tablename__ = "order_items"

    id = db.Column(db.Integer, primary_key=True)
    order_id = db.Column(db.Integer, db.ForeignKey("orders.id"), nullable=False, index=True)
    product_id = db.Column(db.Integer, db.ForeignKey("products.id"), nullable=False, index=True)
    product_title = db.Column(db.String(255), nullable=False)
    price = db.Column(db.Integer, nullable=False)

    order = db.relationship("Order", back_populates="items")
    product = db.relationship("Product", back_populates="order_items")


class Transaction(db.Model):
    __tablename__ = "transactions"
    __table_args__ = (
        CheckConstraint(
            "status IN ('pending', 'paid', 'cancelled')",
            name="ck_transactions_status",
        ),
    )

    id = db.Column(db.Integer, primary_key=True)
    reference_code = db.Column(db.String(40), nullable=False, unique=True, index=True)
    order_id = db.Column(db.Integer, db.ForeignKey("orders.id"), nullable=False, index=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False, index=True)
    amount = db.Column(db.Integer, nullable=False)
    method = db.Column(db.String(50), nullable=False)
    status = db.Column(db.String(20), nullable=False)
    note = db.Column(db.Text)
    created_at = db.Column(db.DateTime, nullable=False, server_default=func.current_timestamp())

    order = db.relationship("Order", back_populates="transactions")
    user = db.relationship("User", back_populates="transactions")


class AdminSetting(db.Model):
    __tablename__ = "admin_settings"

    id = db.Column(db.Integer, primary_key=True)
    management_key_hash = db.Column(db.String(255), nullable=False)
    updated_at = db.Column(db.DateTime, nullable=False, server_default=func.current_timestamp())


def normalize_email(value):
    return (value or "").strip().lower()


def datetime_to_text(value):
    if value is None:
        return ""
    if isinstance(value, str):
        return value
    return value.strftime("%Y-%m-%d %H:%M:%S")


def format_currency(amount):
    value = int(amount or 0)
    parts = []
    while value >= 1000:
        value, remainder = divmod(value, 1000)
        parts.insert(0, f"{remainder:03d}")
    parts.insert(0, str(value))
    return f"{'.'.join(parts)} đ"


def make_code(prefix):
    return f"{prefix}-{uuid.uuid4().hex[:8].upper()}"


def segment_label(segment_id):
    return SEGMENT_LOOKUP.get(segment_id, {}).get("label", "Khác")


def user_to_dict(user):
    return {
        "id": user.id,
        "full_name": user.full_name,
        "email": user.email,
        "role": user.role,
        "created_at": datetime_to_text(user.created_at),
    }


def product_to_dict(product):
    return {
        "id": product.id,
        "title": product.title,
        "game": product.game,
        "description": product.description,
        "price": product.price,
        "segment": product.segment,
        "rank_label": product.rank_label,
        "skins": product.skins,
        "server_name": product.server_name,
        "security_info": product.security_info,
        "stock_status": product.stock_status,
        "featured": product.featured,
        "visual_style": product.visual_style,
        "created_at": datetime_to_text(product.created_at),
        "updated_at": datetime_to_text(product.updated_at),
    }


def order_to_dict(order):
    return {
        "id": order.id,
        "order_code": order.order_code,
        "user_id": order.user_id,
        "total_amount": order.total_amount,
        "status": order.status,
        "payment_status": order.payment_status,
        "payment_method": order.payment_method,
        "buyer_note": order.buyer_note,
        "created_at": datetime_to_text(order.created_at),
        "updated_at": datetime_to_text(order.updated_at),
    }


def order_item_to_dict(item):
    return {
        "id": item.id,
        "order_id": item.order_id,
        "product_id": item.product_id,
        "product_title": item.product_title,
        "price": item.price,
    }


def transaction_to_dict(transaction):
    return {
        "id": transaction.id,
        "reference_code": transaction.reference_code,
        "order_id": transaction.order_id,
        "user_id": transaction.user_id,
        "amount": transaction.amount,
        "method": transaction.method,
        "status": transaction.status,
        "note": transaction.note,
        "created_at": datetime_to_text(transaction.created_at),
    }


def is_api_request():
    return request.path.startswith("/api/")


def api_error(message, status_code=400, details=None):
    payload = {"ok": False, "error": message}
    if details:
        payload["details"] = details
    return jsonify(payload), status_code


def render_error(status_code, message=None):
    default_messages = {
        400: "Dữ liệu gửi lên chưa hợp lệ. Vui lòng kiểm tra lại.",
        403: "Bạn chưa có quyền truy cập chức năng này.",
        404: "Nội dung bạn yêu cầu không tồn tại hoặc đã bị xóa.",
        500: "Có lỗi nội bộ xảy ra. Vui lòng thử lại sau.",
    }
    error_message = message or default_messages.get(status_code, "Đã xảy ra lỗi.")
    if is_api_request():
        return jsonify({"ok": False, "error": error_message, "status": status_code}), status_code
    return (
        render_template(
            "error.html",
            error_code=status_code,
            error_title=ERROR_TITLES.get(status_code, "Đã Có Lỗi"),
            error_message=error_message,
        ),
        status_code,
    )


def validate_full_name(full_name):
    errors = []
    if not full_name:
        errors.append("Họ tên không được để trống.")
    elif len(full_name) < 2:
        errors.append("Họ tên cần ít nhất 2 ký tự.")
    elif len(full_name) > 120:
        errors.append("Họ tên quá dài.")
    return errors


def validate_email(email):
    errors = []
    if not email:
        errors.append("Email không được để trống.")
        return errors
    if len(email) > 320:
        errors.append("Email quá dài.")
    if not EMAIL_REGEX.match(email):
        errors.append("Email không đúng định dạng hợp lệ.")
    return errors


def validate_password_strength(password):
    errors = []
    if not password:
        errors.append("Mật khẩu không được để trống.")
        return errors
    if len(password) < 8:
        errors.append("Mật khẩu cần ít nhất 8 ký tự.")
    if len(password) > 72:
        errors.append("Mật khẩu quá dài (tối đa 72 ký tự).")
    if not any(char.islower() for char in password):
        errors.append("Mật khẩu phải có ít nhất 1 chữ thường.")
    if not any(char.isupper() for char in password):
        errors.append("Mật khẩu phải có ít nhất 1 chữ hoa.")
    if not any(char.isdigit() for char in password):
        errors.append("Mật khẩu phải có ít nhất 1 chữ số.")
    if not any(not char.isalnum() for char in password):
        errors.append("Mật khẩu phải có ít nhất 1 ký tự đặc biệt.")
    return errors


def parse_non_negative_int(raw_value, label, errors):
    value = (raw_value or "").strip()
    if not value:
        return None
    try:
        parsed = int(value)
    except ValueError:
        errors.append(f"{label} phải là số nguyên.")
        return None
    if parsed < 0:
        errors.append(f"{label} không được âm.")
        return None
    return parsed


def parse_positive_int(raw_value, default_value):
    try:
        parsed = int(raw_value)
        if parsed > 0:
            return parsed
    except (TypeError, ValueError):
        pass
    return default_value


def build_product_filter_state(args, strict=False):
    errors = []
    query_text = (args.get("q", "") or "").strip()
    segment = (args.get("segment", "all") or "all").strip()
    game = (args.get("game", "all") or "all").strip()
    sort = (args.get("sort", "featured") or "featured").strip()

    raw_min_price = (args.get("min_price", "") or "").strip()
    raw_max_price = (args.get("max_price", "") or "").strip()

    if segment != "all" and segment not in SEGMENT_LOOKUP:
        if strict:
            errors.append("Phân khúc giá không hợp lệ.")
        segment = "all"

    if sort not in VALID_PRODUCT_SORT:
        if strict:
            errors.append("Giá trị sắp xếp không hợp lệ.")
        sort = "featured"

    min_price = parse_non_negative_int(raw_min_price, "Giá từ", errors)
    max_price = parse_non_negative_int(raw_max_price, "Giá đến", errors)

    if min_price is not None and max_price is not None and min_price > max_price:
        min_price, max_price = max_price, min_price

    return (
        {
            "q": query_text,
            "segment": segment,
            "game": game or "all",
            "sort": sort,
            "min_price": min_price,
            "max_price": max_price,
            "raw_min_price": raw_min_price,
            "raw_max_price": raw_max_price,
        },
        errors,
    )


def apply_product_filters(query, filter_state):
    if filter_state["q"]:
        keyword = f"%{filter_state['q']}%"
        query = query.filter(
            or_(
                Product.title.ilike(keyword),
                Product.game.ilike(keyword),
                Product.description.ilike(keyword),
                Product.rank_label.ilike(keyword),
            )
        )

    if filter_state["segment"] != "all":
        query = query.filter(Product.segment == filter_state["segment"])

    if filter_state["game"] != "all":
        query = query.filter(Product.game == filter_state["game"])

    if filter_state["min_price"] is not None:
        query = query.filter(Product.price >= filter_state["min_price"])
    if filter_state["max_price"] is not None:
        query = query.filter(Product.price <= filter_state["max_price"])

    sort = filter_state["sort"]
    if sort == "price_asc":
        query = query.order_by(Product.price.asc(), Product.id.desc())
    elif sort == "price_desc":
        query = query.order_by(Product.price.desc(), Product.id.desc())
    elif sort == "newest":
        query = query.order_by(Product.created_at.desc(), Product.id.desc())
    else:
        query = query.order_by(Product.featured.desc(), Product.price.asc(), Product.id.desc())

    return query


def get_cart_ids():
    raw_cart = session.get("cart", [])
    cleaned = []
    for item in raw_cart:
        try:
            cleaned.append(int(item))
        except (TypeError, ValueError):
            continue
    return list(dict.fromkeys(cleaned))


def save_cart(cart_ids):
    cleaned = []
    for item in cart_ids:
        try:
            cleaned.append(int(item))
        except (TypeError, ValueError):
            continue
    session["cart"] = list(dict.fromkeys(cleaned))
    session.modified = True


def fetch_products_by_ids(product_ids, only_available=False):
    ids = [int(product_id) for product_id in product_ids]
    if not ids:
        return []
    query = Product.query.filter(Product.id.in_(ids))
    if only_available:
        query = query.filter(Product.stock_status == "available")
    products = query.all()
    order_lookup = {product_id: index for index, product_id in enumerate(ids)}
    return sorted(products, key=lambda product: order_lookup.get(product.id, 0))


def csrf_token():
    token = session.get("_csrf_token")
    if not token:
        token = secrets.token_hex(16)
        session["_csrf_token"] = token
    return token


def validate_csrf():
    if request.form.get("_csrf_token") != session.get("_csrf_token"):
        abort(400, "CSRF token không hợp lệ.")


def require_admin_management_key():
    raw_key = request.form.get("management_key", "")
    if not raw_key:
        flash("Vui lòng nhập khóa bảo mật quản trị.", "danger")
        return False

    key_row = db.session.get(AdminSetting, 1)
    if key_row is None or not check_password_hash(key_row.management_key_hash, raw_key):
        flash("Khóa bảo mật quản trị không đúng.", "danger")
        return False
    return True


def login_required(view):
    @wraps(view)
    def wrapped_view(**kwargs):
        if g.user is None:
            flash("Bạn cần đăng nhập để tiếp tục.", "warning")
            return redirect(url_for("login", next=request.path))
        return view(**kwargs)

    return wrapped_view


def admin_required(view):
    @wraps(view)
    def wrapped_view(**kwargs):
        if g.user is None:
            flash("Bạn cần đăng nhập để vào khu vực admin.", "warning")
            return redirect(url_for("login", next=request.path))
        if g.user["role"] != "admin":
            abort(403)
        return view(**kwargs)

    return wrapped_view


def customer_required(view):
    @wraps(view)
    def wrapped_view(**kwargs):
        if g.user is None:
            flash("Bạn cần đăng nhập để tiếp tục.", "warning")
            return redirect(url_for("login", next=request.path))
        if g.user["role"] != "customer":
            flash("Khu vực này chỉ dành cho khách hàng mua acc.", "warning")
            return redirect(url_for("admin_dashboard"))
        return view(**kwargs)

    return wrapped_view


def api_login_required(view):
    @wraps(view)
    def wrapped_view(**kwargs):
        if g.user is None:
            return api_error("Bạn cần đăng nhập để dùng API này.", status_code=401)
        return view(**kwargs)

    return wrapped_view


def api_admin_required(view):
    @wraps(view)
    def wrapped_view(**kwargs):
        if g.user is None:
            return api_error("Bạn cần đăng nhập admin để dùng API này.", status_code=401)
        if g.user["role"] != "admin":
            return api_error("Bạn không có quyền truy cập API quản trị.", status_code=403)
        return view(**kwargs)

    return wrapped_view


def ensure_database():
    db.create_all()

    # Safe migration: ensure account_details column exists in products table without data loss
    try:
        with db.engine.connect() as conn:
            res = conn.exec_driver_sql("PRAGMA table_info(products)")
            existing_cols = [row[1] for row in res.fetchall()]
            if "account_details" not in existing_cols:
                conn.exec_driver_sql("ALTER TABLE products ADD COLUMN account_details TEXT DEFAULT ''")
                conn.commit()
    except Exception as exc:
        app.logger.warning("Lỗi kiểm tra migration account_details: %s", exc)

    admin_user = User.query.filter_by(email=ADMIN_SEED_EMAIL).first()
    if admin_user is None:
        admin_user = User(
            full_name=ADMIN_SEED_NAME or "Shop Owner",
            email=ADMIN_SEED_EMAIL,
            password_hash=generate_password_hash(ADMIN_SEED_PASSWORD),
            role="admin",
        )
        db.session.add(admin_user)
    else:
        if os.environ.get("SHOPACC_ADMIN_NAME"):
            admin_user.full_name = ADMIN_SEED_NAME
        admin_user.role = "admin"

    for legacy_email in ("admin@shopacc.local", "demo@shopacc.local"):
        if legacy_email == ADMIN_SEED_EMAIL:
            continue
        legacy_user = User.query.filter_by(email=legacy_email).first()
        if legacy_user:
            legacy_user.password_hash = generate_password_hash(secrets.token_hex(24))

    setting = db.session.get(AdminSetting, 1)
    if setting is None:
        db.session.add(
            AdminSetting(
                id=1,
                management_key_hash=generate_password_hash(ADMIN_MANAGEMENT_KEY),
                updated_at=datetime.now(),
            )
        )
    else:
        # Only overwrite DB key if explicitly configured in environment
        if os.environ.get("SHOPACC_ADMIN_MANAGEMENT_KEY"):
            setting.management_key_hash = generate_password_hash(ADMIN_MANAGEMENT_KEY)
            setting.updated_at = datetime.now()

    if Product.query.count() == 0:
        for payload in SEED_PRODUCTS:
            db.session.add(Product(**payload))

    db.session.commit()


@app.context_processor
def inject_globals():
    return {
        "segments": SEGMENTS,
        "payment_methods": PAYMENT_METHODS,
        "segment_label": segment_label,
        "csrf_token": csrf_token,
        "cart_count": len(get_cart_ids()),
        "config": app.config,
        "now_year": datetime.now().year,
        "enable_sandbox": ENABLE_SANDBOX_PAYMENT,
    }


@app.template_filter("money")
def money_filter(value):
    return format_currency(value)


@app.before_request
def load_logged_in_user():
    g.user = None
    g.user_model = None
    user_id = session.get("user_id")
    if not user_id:
        return
    try:
        user_id = int(user_id)
    except (TypeError, ValueError):
        session.pop("user_id", None)
        return
    user = db.session.get(User, user_id)
    if user is None:
        session.pop("user_id", None)
        return
    g.user_model = user
    g.user = user_to_dict(user)


@app.after_request
def set_security_headers(response):
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "SAMEORIGIN"
    response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
    return response


@app.errorhandler(400)
def handle_bad_request(error):
    description = getattr(error, "description", None)
    return render_error(400, description)


@app.errorhandler(403)
def handle_forbidden(error):
    description = getattr(error, "description", None)
    return render_error(403, description)


@app.errorhandler(404)
def handle_not_found(error):
    description = getattr(error, "description", None)
    return render_error(404, description)


@app.errorhandler(500)
def handle_server_error(error):
    description = getattr(error, "description", None)
    return render_error(500, description)


@app.errorhandler(Exception)
def handle_unexpected_error(error):
    if isinstance(error, HTTPException):
        return error
    db.session.rollback()
    app.logger.exception("Unhandled exception: %s", error)
    return render_error(500, "Có lỗi nội bộ xảy ra. Vui lòng thử lại sau.")


@app.route("/")
def home():
    filter_state, filter_errors = build_product_filter_state(request.args)
    for error in filter_errors:
        flash(error, "warning")

    available_query = Product.query.filter_by(stock_status="available")

    game_rows = (
        db.session.query(Product.game)
        .filter(Product.stock_status == "available")
        .distinct()
        .order_by(Product.game.asc())
        .all()
    )
    games = [row[0] for row in game_rows]
    if filter_state["game"] != "all" and filter_state["game"] not in games:
        filter_state["game"] = "all"

    products_query = apply_product_filters(available_query, filter_state)
    result_count = products_query.count()
    products = products_query.limit(120).all()

    counts_by_segment = {segment["id"]: 0 for segment in SEGMENTS}
    for product in products:
        counts_by_segment[product.segment] = counts_by_segment.get(product.segment, 0) + 1
    tier_cards = [{**segment, "count": counts_by_segment.get(segment["id"], 0)} for segment in SEGMENTS]

    stats = {
        "available_count": Product.query.filter_by(stock_status="available").count(),
        "featured_count": Product.query.filter(
            Product.stock_status == "available",
            Product.featured == 1,
        ).count(),
        "customer_count": User.query.filter_by(role="customer").count(),
    }

    has_filter = bool(
        filter_state["q"]
        or filter_state["segment"] != "all"
        or filter_state["game"] != "all"
        or filter_state["min_price"] is not None
        or filter_state["max_price"] is not None
        or filter_state["sort"] != "featured"
    )

    return render_template(
        "home.html",
        products=[product_to_dict(product) for product in products],
        tier_cards=tier_cards,
        stats=stats,
        games=games,
        search_filters=filter_state,
        search_meta={"result_count": result_count, "has_filter": has_filter},
    )


@app.route("/register", methods=("GET", "POST"))
def register():
    form_data = {"full_name": "", "email": ""}
    if request.method == "POST":
        validate_csrf()
        full_name = request.form.get("full_name", "").strip()
        email = normalize_email(request.form.get("email"))
        password = request.form.get("password", "")
        confirm_password = request.form.get("confirm_password", "")

        form_data = {"full_name": full_name, "email": email}
        errors = []
        errors.extend(validate_full_name(full_name))
        errors.extend(validate_email(email))
        errors.extend(validate_password_strength(password))
        if password != confirm_password:
            errors.append("Mật khẩu xác nhận chưa khớp.")

        if User.query.filter_by(email=email).first():
            errors.append("Email này đã được sử dụng.")

        if errors:
            for error in errors:
                flash(error, "danger")
            return render_template("register.html", form_data=form_data)

        user = User(
            full_name=full_name,
            email=email,
            password_hash=generate_password_hash(password),
            role="customer",
        )
        db.session.add(user)
        db.session.commit()

        session.clear()
        session["user_id"] = user.id
        session["_csrf_token"] = secrets.token_hex(16)

        flash("Tạo tài khoản thành công.", "success")
        return redirect(url_for("dashboard"))

    return render_template("register.html", form_data=form_data)


@app.route("/login", methods=("GET", "POST"))
def login():
    if request.method == "POST":
        validate_csrf()
        email = normalize_email(request.form.get("email"))
        password = request.form.get("password", "")

        user = User.query.filter_by(email=email).first()
        if user is None or not check_password_hash(user.password_hash, password):
            flash("Email hoặc mật khẩu chưa đúng.", "danger")
            return render_template("login.html")

        session.clear()
        session["user_id"] = user.id
        session["_csrf_token"] = secrets.token_hex(16)

        next_url = request.args.get("next", "")
        if next_url.startswith("/"):
            return redirect(next_url)
        if user.role == "admin":
            return redirect(url_for("admin_dashboard"))
        return redirect(url_for("dashboard"))

    return render_template("login.html")


@app.route("/logout", methods=("POST",))
def logout():
    validate_csrf()
    session.clear()
    flash("Bạn đã đăng xuất.", "success")
    return redirect(url_for("home"))


@app.route("/cart")
@customer_required
def cart():
    products = fetch_products_by_ids(get_cart_ids())
    total = sum(product.price for product in products)
    can_checkout = bool(products) and all(product.stock_status == "available" for product in products)
    return render_template(
        "cart.html",
        products=[product_to_dict(product) for product in products],
        total=total,
        can_checkout=can_checkout,
    )


@app.route("/cart/add/<int:product_id>", methods=("POST",))
@customer_required
def add_to_cart(product_id):
    validate_csrf()
    product = db.session.get(Product, product_id)
    if product is None:
        abort(404)
    if product.stock_status != "available":
        flash("Acc này hiện không còn sẵn để mua.", "warning")
        return redirect(url_for("home"))

    cart_ids = get_cart_ids()
    if product_id not in cart_ids:
        cart_ids.append(product_id)
        save_cart(cart_ids)
        flash(f"Đã thêm {product.title} vào giỏ hàng.", "success")
    else:
        flash("Acc này đã có trong giỏ hàng của bạn.", "info")
    return redirect(request.referrer or url_for("home"))


@app.route("/cart/remove/<int:product_id>", methods=("POST",))
@customer_required
def remove_from_cart(product_id):
    validate_csrf()
    cart_ids = [item for item in get_cart_ids() if item != product_id]
    save_cart(cart_ids)
    flash("Đã xóa acc khỏi giỏ hàng.", "success")
    return redirect(url_for("cart"))


@app.route("/checkout", methods=("GET", "POST"))
@customer_required
def checkout():
    products = fetch_products_by_ids(get_cart_ids())
    if not products:
        flash("Giỏ hàng đang trống.", "warning")
        return redirect(url_for("cart"))

    unavailable = [product for product in products if product.stock_status != "available"]
    if unavailable:
        flash("Một số acc trong giỏ không còn sẵn. Vui lòng kiểm tra lại.", "danger")
        return redirect(url_for("cart"))

    total = sum(product.price for product in products)

    if request.method == "POST":
        validate_csrf()
        payment_method = request.form.get("payment_method", "")
        buyer_note = request.form.get("buyer_note", "").strip()

        if payment_method not in PAYMENT_METHODS:
            flash("Phương thức thanh toán không hợp lệ.", "danger")
            return render_template(
                "checkout.html",
                products=[product_to_dict(product) for product in products],
                total=total,
            )

        payment_meta = PAYMENT_METHODS[payment_method]
        payment_status = "paid" if payment_meta["instant"] else "pending"
        order_status = "completed" if payment_meta["instant"] else "awaiting_payment"
        product_status = "sold" if payment_meta["instant"] else "reserved"

        try:
            # Atomic reservation check: ensure no concurrent checkout buys the same account
            for product in products:
                rows_updated = (
                    Product.query.filter(
                        Product.id == product.id,
                        Product.stock_status == "available",
                    ).update(
                        {
                            "stock_status": product_status,
                            "updated_at": datetime.now(),
                        },
                        synchronize_session="fetch",
                    )
                )
                if rows_updated != 1:
                    raise ValueError(
                        f"Tài khoản '{product.title}' vừa được người khác đặt mua trước. Vui lòng kiểm tra lại giỏ hàng."
                    )

            order = Order(
                order_code=make_code("ORD"),
                user_id=g.user["id"],
                total_amount=total,
                status=order_status,
                payment_status=payment_status,
                payment_method=payment_method,
                buyer_note=buyer_note,
                updated_at=datetime.now(),
            )
            db.session.add(order)
            db.session.flush()

            for product in products:
                db.session.add(
                    OrderItem(
                        order_id=order.id,
                        product_id=product.id,
                        product_title=product.title,
                        price=product.price,
                    )
                )

            db.session.add(
                Transaction(
                    reference_code=make_code("TXN"),
                    order_id=order.id,
                    user_id=g.user["id"],
                    amount=total,
                    method=payment_method,
                    status=payment_status,
                    note=buyer_note,
                )
            )

            db.session.commit()
        except ValueError as exc:
            db.session.rollback()
            flash(str(exc), "danger")
            return redirect(url_for("cart"))
        except SQLAlchemyError:
            db.session.rollback()
            flash("Không thể tạo đơn hàng lúc này. Vui lòng thử lại.", "danger")
            return redirect(url_for("cart"))

        save_cart([])
        if payment_meta["instant"]:
            flash("Thanh toán demo thành công. Đơn hàng của bạn đã được hoàn tất.", "success")
        else:
            flash("Đơn hàng đã được tạo và đang chờ admin xác nhận thanh toán.", "success")
        return redirect(url_for("order_detail", order_id=order.id))

    return render_template(
        "checkout.html",
        products=[product_to_dict(product) for product in products],
        total=total,
    )


@app.route("/dashboard")
@customer_required
def dashboard():
    user_id = g.user["id"]
    month_key = datetime.now().strftime("%Y-%m")

    total_orders = Order.query.filter_by(user_id=user_id).count()
    paid_orders = Order.query.filter_by(user_id=user_id, payment_status="paid").count()
    pending_orders = Order.query.filter_by(user_id=user_id, payment_status="pending").count()

    spent = (
        db.session.query(func.coalesce(func.sum(Order.total_amount), 0))
        .filter(Order.user_id == user_id, Order.payment_status == "paid")
        .scalar()
        or 0
    )
    pending_amount = (
        db.session.query(func.coalesce(func.sum(Order.total_amount), 0))
        .filter(Order.user_id == user_id, Order.payment_status == "pending")
        .scalar()
        or 0
    )
    avg_paid_order = (
        db.session.query(func.coalesce(func.avg(Order.total_amount), 0))
        .filter(Order.user_id == user_id, Order.payment_status == "paid")
        .scalar()
        or 0
    )
    month_orders = (
        db.session.query(func.count(Order.id))
        .filter(
            Order.user_id == user_id,
            func.strftime("%Y-%m", Order.created_at) == month_key,
        )
        .scalar()
        or 0
    )
    month_spent = (
        db.session.query(func.coalesce(func.sum(Order.total_amount), 0))
        .filter(
            Order.user_id == user_id,
            Order.payment_status == "paid",
            func.strftime("%Y-%m", Order.created_at) == month_key,
        )
        .scalar()
        or 0
    )

    completion_rate = round((paid_orders / total_orders) * 100, 1) if total_orders else 0

    recent_order_rows = (
        db.session.query(Order, func.count(OrderItem.id).label("item_count"))
        .outerjoin(OrderItem, OrderItem.order_id == Order.id)
        .filter(Order.user_id == user_id)
        .group_by(Order.id)
        .order_by(Order.created_at.desc())
        .limit(5)
        .all()
    )
    recent_orders = []
    for order, item_count in recent_order_rows:
        order_data = order_to_dict(order)
        order_data["item_count"] = int(item_count or 0)
        recent_orders.append(order_data)

    recent_transaction_rows = (
        db.session.query(Transaction, Order.order_code)
        .join(Order, Order.id == Transaction.order_id)
        .filter(Transaction.user_id == user_id)
        .order_by(Transaction.created_at.desc())
        .limit(5)
        .all()
    )
    recent_transactions = []
    for transaction, order_code in recent_transaction_rows:
        transaction_data = transaction_to_dict(transaction)
        transaction_data["order_code"] = order_code
        recent_transactions.append(transaction_data)

    segment_rows = (
        db.session.query(
            Product.segment,
            func.count(OrderItem.id).label("item_count"),
            func.coalesce(func.sum(OrderItem.price), 0).label("total"),
        )
        .join(OrderItem, OrderItem.product_id == Product.id)
        .join(Order, Order.id == OrderItem.order_id)
        .filter(Order.user_id == user_id, Order.payment_status == "paid")
        .group_by(Product.segment)
        .order_by(func.sum(OrderItem.price).desc())
        .all()
    )
    segment_summary = [
        {
            "segment": segment_id,
            "label": segment_label(segment_id),
            "item_count": int(item_count or 0),
            "total": int(total or 0),
        }
        for segment_id, item_count, total in segment_rows
    ]

    stats = {
        "orders": total_orders,
        "paid_orders": paid_orders,
        "pending_orders": pending_orders,
        "spent": int(spent),
        "pending_amount": int(pending_amount),
        "avg_paid_order": int(avg_paid_order),
        "month_orders": int(month_orders),
        "month_spent": int(month_spent),
        "completion_rate": completion_rate,
    }

    return render_template(
        "dashboard.html",
        stats=stats,
        recent_orders=recent_orders,
        recent_transactions=recent_transactions,
        segment_summary=segment_summary,
    )


@app.route("/history")
@customer_required
def history():
    user_id = g.user["id"]
    orders_rows = (
        db.session.query(Order, func.count(OrderItem.id).label("item_count"))
        .outerjoin(OrderItem, OrderItem.order_id == Order.id)
        .filter(Order.user_id == user_id)
        .group_by(Order.id)
        .order_by(Order.created_at.desc())
        .all()
    )
    orders = []
    for order, item_count in orders_rows:
        order_data = order_to_dict(order)
        order_data["item_count"] = int(item_count or 0)
        orders.append(order_data)

    transaction_rows = (
        db.session.query(Transaction, Order.order_code)
        .join(Order, Order.id == Transaction.order_id)
        .filter(Transaction.user_id == user_id)
        .order_by(Transaction.created_at.desc())
        .all()
    )
    transactions = []
    for transaction, order_code in transaction_rows:
        transaction_data = transaction_to_dict(transaction)
        transaction_data["order_code"] = order_code
        transactions.append(transaction_data)

    return render_template("history.html", orders=orders, transactions=transactions)


@app.route("/orders/<int:order_id>")
@login_required
def order_detail(order_id):
    query = Order.query.filter_by(id=order_id)
    if g.user["role"] != "admin":
        query = query.filter_by(user_id=g.user["id"])
    order = query.first()
    if order is None:
        abort(404)

    items = OrderItem.query.filter_by(order_id=order.id).order_by(OrderItem.id.asc()).all()
    transaction = Transaction.query.filter_by(order_id=order.id).order_by(Transaction.id.desc()).first()

    # Deliver account credentials ONLY if order is fully confirmed and paid
    is_paid_and_completed = (order.payment_status == "paid" and order.status == "completed")
    items_payload = []
    for item in items:
        item_data = order_item_to_dict(item)
        if is_paid_and_completed:
            prod = db.session.get(Product, item.product_id)
            item_data["account_details"] = getattr(prod, "account_details", "") if prod else ""
        else:
            item_data["account_details"] = None
        items_payload.append(item_data)

    return render_template(
        "order_detail.html",
        order=order_to_dict(order),
        items=items_payload,
        transaction=transaction_to_dict(transaction) if transaction else None,
    )


@app.route("/admin")
@admin_required
def admin_dashboard():
    query_text = request.args.get("q", "").strip()
    order_payment = request.args.get("order_payment", "all")
    order_status = request.args.get("order_status", "all")
    transaction_status = request.args.get("transaction_status", "all")
    product_status = request.args.get("product_status", "all")
    user_role = request.args.get("user_role", "all")
    product_segment = request.args.get("product_segment", "all")

    if order_payment not in {"all", *VALID_PAYMENT_STATUS}:
        order_payment = "all"
    if order_status not in {"all", *VALID_ORDER_STATUS}:
        order_status = "all"
    if transaction_status not in {"all", *VALID_PAYMENT_STATUS}:
        transaction_status = "all"
    if product_status not in {"all", *VALID_STOCK_STATUS}:
        product_status = "all"
    if user_role not in {"all", *VALID_USER_ROLE}:
        user_role = "all"
    if product_segment not in {"all", *SEGMENT_LOOKUP.keys()}:
        product_segment = "all"

    month_key = datetime.now().strftime("%Y-%m")
    paid_orders_count = Order.query.filter_by(payment_status="paid").count()
    total_orders_count = Order.query.count()

    stats = {
        "users": User.query.count(),
        "admins": User.query.filter_by(role="admin").count(),
        "customers": User.query.filter_by(role="customer").count(),
        "available_products": Product.query.filter_by(stock_status="available").count(),
        "reserved_products": Product.query.filter_by(stock_status="reserved").count(),
        "sold_products": Product.query.filter_by(stock_status="sold").count(),
        "pending_orders": Order.query.filter_by(payment_status="pending").count(),
        "pending_transactions": Transaction.query.filter_by(status="pending").count(),
        "revenue": (
            db.session.query(func.coalesce(func.sum(Order.total_amount), 0))
            .filter(Order.payment_status == "paid")
            .scalar()
            or 0
        ),
        "monthly_revenue": (
            db.session.query(func.coalesce(func.sum(Order.total_amount), 0))
            .filter(
                Order.payment_status == "paid",
                func.strftime("%Y-%m", Order.created_at) == month_key,
            )
            .scalar()
            or 0
        ),
        "pending_amount": (
            db.session.query(func.coalesce(func.sum(Order.total_amount), 0))
            .filter(Order.payment_status == "pending")
            .scalar()
            or 0
        ),
        "average_ticket": (
            db.session.query(func.coalesce(func.avg(Order.total_amount), 0))
            .filter(Order.payment_status == "paid")
            .scalar()
            or 0
        ),
        "order_completion_rate": round((paid_orders_count / total_orders_count) * 100, 1)
        if total_orders_count
        else 0,
    }

    orders_query = (
        db.session.query(Order, User.full_name, User.email, func.count(OrderItem.id).label("item_count"))
        .join(User, User.id == Order.user_id)
        .outerjoin(OrderItem, OrderItem.order_id == Order.id)
    )
    if query_text:
        keyword = f"%{query_text}%"
        orders_query = orders_query.filter(
            or_(
                Order.order_code.ilike(keyword),
                User.full_name.ilike(keyword),
                User.email.ilike(keyword),
            )
        )
    if order_payment != "all":
        orders_query = orders_query.filter(Order.payment_status == order_payment)
    if order_status != "all":
        orders_query = orders_query.filter(Order.status == order_status)

    recent_orders = []
    for order, full_name, email, item_count in (
        orders_query.group_by(Order.id, User.full_name, User.email)
        .order_by(Order.created_at.desc())
        .limit(60)
        .all()
    ):
        row = order_to_dict(order)
        row["full_name"] = full_name
        row["email"] = email
        row["item_count"] = int(item_count or 0)
        recent_orders.append(row)

    transactions_query = (
        db.session.query(Transaction, Order.order_code, User.full_name, User.email)
        .join(Order, Order.id == Transaction.order_id)
        .join(User, User.id == Transaction.user_id)
    )
    if query_text:
        keyword = f"%{query_text}%"
        transactions_query = transactions_query.filter(
            or_(
                Transaction.reference_code.ilike(keyword),
                Order.order_code.ilike(keyword),
                User.full_name.ilike(keyword),
                User.email.ilike(keyword),
            )
        )
    if transaction_status != "all":
        transactions_query = transactions_query.filter(Transaction.status == transaction_status)

    recent_transactions = []
    for transaction, order_code, full_name, email in (
        transactions_query.order_by(Transaction.created_at.desc()).limit(80).all()
    ):
        row = transaction_to_dict(transaction)
        row["order_code"] = order_code
        row["full_name"] = full_name
        row["email"] = email
        recent_transactions.append(row)

    products_query = db.session.query(Product, func.count(OrderItem.id).label("sold_count")).outerjoin(
        OrderItem,
        OrderItem.product_id == Product.id,
    )
    if query_text:
        keyword = f"%{query_text}%"
        products_query = products_query.filter(
            or_(Product.title.ilike(keyword), Product.game.ilike(keyword))
        )
    if product_status != "all":
        products_query = products_query.filter(Product.stock_status == product_status)
    if product_segment != "all":
        products_query = products_query.filter(Product.segment == product_segment)

    products = []
    for product, sold_count in (
        products_query.group_by(Product.id)
        .order_by(Product.created_at.desc(), Product.id.desc())
        .limit(120)
        .all()
    ):
        row = product_to_dict(product)
        row["sold_count"] = int(sold_count or 0)
        products.append(row)

    order_count_sub = (
        db.session.query(Order.user_id.label("user_id"), func.count(Order.id).label("order_count"))
        .group_by(Order.user_id)
        .subquery()
    )
    txn_count_sub = (
        db.session.query(
            Transaction.user_id.label("user_id"),
            func.count(Transaction.id).label("transaction_count"),
        )
        .group_by(Transaction.user_id)
        .subquery()
    )

    users_query = (
        db.session.query(
            User,
            func.coalesce(order_count_sub.c.order_count, 0).label("order_count"),
            func.coalesce(txn_count_sub.c.transaction_count, 0).label("transaction_count"),
        )
        .outerjoin(order_count_sub, order_count_sub.c.user_id == User.id)
        .outerjoin(txn_count_sub, txn_count_sub.c.user_id == User.id)
    )
    if query_text:
        keyword = f"%{query_text}%"
        users_query = users_query.filter(
            or_(User.full_name.ilike(keyword), User.email.ilike(keyword))
        )
    if user_role != "all":
        users_query = users_query.filter(User.role == user_role)

    users = []
    for user, order_count, transaction_count in (
        users_query.order_by(User.created_at.desc(), User.id.desc()).limit(120).all()
    ):
        row = user_to_dict(user)
        row["order_count"] = int(order_count or 0)
        row["transaction_count"] = int(transaction_count or 0)
        users.append(row)

    segment_sales_rows = (
        db.session.query(
            Product.segment,
            func.count(OrderItem.id).label("sold_count"),
            func.coalesce(func.sum(OrderItem.price), 0).label("revenue"),
        )
        .join(OrderItem, OrderItem.product_id == Product.id)
        .join(Order, Order.id == OrderItem.order_id)
        .filter(Order.payment_status == "paid")
        .group_by(Product.segment)
        .order_by(func.sum(OrderItem.price).desc())
        .limit(5)
        .all()
    )
    segment_sales = [
        {
            "segment": segment_id,
            "label": segment_label(segment_id),
            "sold_count": int(sold_count or 0),
            "revenue": int(revenue or 0),
        }
        for segment_id, sold_count, revenue in segment_sales_rows
    ]

    top_customer_rows = (
        db.session.query(
            User.full_name,
            User.email,
            func.count(Order.id).label("paid_orders"),
            func.coalesce(func.sum(Order.total_amount), 0).label("total_spent"),
        )
        .join(Order, Order.user_id == User.id)
        .filter(Order.payment_status == "paid")
        .group_by(User.id)
        .order_by(func.sum(Order.total_amount).desc())
        .limit(5)
        .all()
    )
    top_customers = [
        {
            "full_name": full_name,
            "email": email,
            "paid_orders": int(paid_orders or 0),
            "total_spent": int(total_spent or 0),
        }
        for full_name, email, paid_orders, total_spent in top_customer_rows
    ]

    return render_template(
        "admin_dashboard.html",
        stats=stats,
        recent_orders=recent_orders,
        recent_transactions=recent_transactions,
        products=products,
        users=users,
        segment_sales=segment_sales,
        top_customers=top_customers,
        admin_filters={
            "q": query_text,
            "order_payment": order_payment,
            "order_status": order_status,
            "transaction_status": transaction_status,
            "product_status": product_status,
            "user_role": user_role,
            "product_segment": product_segment,
        },
    )


def product_form_defaults(product=None):
    if product is None:
        return {
            "title": "",
            "game": "",
            "description": "",
            "price": "",
            "segment": SEGMENTS[0]["id"],
            "rank_label": "",
            "skins": 0,
            "server_name": "",
            "security_info": "",
            "stock_status": "available",
            "featured": 0,
            "visual_style": PRODUCT_STYLES[0],
            "account_details": "",
        }
    data = product_to_dict(product)
    data["account_details"] = getattr(product, "account_details", "") or ""
    return data


def extract_product_form(form_data):
    errors = []
    title = form_data.get("title", "").strip()
    game = form_data.get("game", "").strip()
    description = form_data.get("description", "").strip()
    rank_label = form_data.get("rank_label", "").strip()
    server_name = form_data.get("server_name", "").strip()
    security_info = form_data.get("security_info", "").strip()
    account_details = form_data.get("account_details", "").strip()
    visual_style = form_data.get("visual_style", "").strip() or PRODUCT_STYLES[0]
    segment = form_data.get("segment", SEGMENTS[0]["id"])
    stock_status = form_data.get("stock_status", "available")
    featured = 1 if form_data.get("featured") == "on" else 0

    try:
        price = int(form_data.get("price", "0"))
    except ValueError:
        price = 0
        errors.append("Giá phải là số nguyên.")

    try:
        skins = int(form_data.get("skins", "0"))
    except ValueError:
        skins = 0
        errors.append("Số skin hoặc vật phẩm phải là số nguyên.")

    if not title or not game or not description or not rank_label or not server_name or not security_info:
        errors.append("Vui lòng nhập đầy đủ các trường bắt buộc.")
    if segment not in SEGMENT_LOOKUP:
        errors.append("Phân khúc giá không hợp lệ.")
    if stock_status not in VALID_STOCK_STATUS:
        errors.append("Trạng thái kho không hợp lệ.")
    if price <= 0:
        errors.append("Giá bán phải lớn hơn 0.")
    if skins < 0:
        errors.append("Số skin hoặc vật phẩm không được âm.")

    values = {
        "title": title,
        "game": game,
        "description": description,
        "price": form_data.get("price", ""),
        "segment": segment,
        "rank_label": rank_label,
        "skins": skins,
        "server_name": server_name,
        "security_info": security_info,
        "account_details": account_details,
        "stock_status": stock_status,
        "featured": featured,
        "visual_style": visual_style,
    }
    payload = {
        "title": title,
        "game": game,
        "description": description,
        "price": price,
        "segment": segment,
        "rank_label": rank_label,
        "skins": skins,
        "server_name": server_name,
        "security_info": security_info,
        "account_details": account_details,
        "stock_status": stock_status,
        "featured": featured,
        "visual_style": visual_style,
    }
    return {"errors": errors, "values": values, "payload": payload}


@app.route("/admin/products/new", methods=("GET", "POST"))
@admin_required
def admin_product_new():
    if request.method == "POST":
        validate_csrf()
        if not require_admin_management_key():
            return redirect(url_for("admin_dashboard"))
        form = extract_product_form(request.form)
        if form["errors"]:
            for error in form["errors"]:
                flash(error, "danger")
            return render_template(
                "admin_product_form.html",
                product=form["values"],
                form_mode="create",
            )

        product = Product(**form["payload"])
        product.updated_at = datetime.now()
        db.session.add(product)
        db.session.commit()
        flash("Đã thêm sản phẩm mới vào kho acc.", "success")
        return redirect(url_for("admin_dashboard"))

    return render_template(
        "admin_product_form.html",
        product=product_form_defaults(),
        form_mode="create",
    )


@app.route("/admin/products/<int:product_id>/edit", methods=("GET", "POST"))
@admin_required
def admin_product_edit(product_id):
    product = db.session.get(Product, product_id)
    if product is None:
        abort(404)

    if request.method == "POST":
        validate_csrf()
        if not require_admin_management_key():
            return redirect(url_for("admin_dashboard"))
        form = extract_product_form(request.form)
        if form["errors"]:
            for error in form["errors"]:
                flash(error, "danger")
            values = product_form_defaults(product)
            values.update(form["values"])
            return render_template(
                "admin_product_form.html",
                product=values,
                form_mode="edit",
            )

        for key, value in form["payload"].items():
            setattr(product, key, value)
        product.updated_at = datetime.now()
        db.session.commit()
        flash("Đã cập nhật sản phẩm.", "success")
        return redirect(url_for("admin_dashboard"))

    return render_template(
        "admin_product_form.html",
        product=product_form_defaults(product),
        form_mode="edit",
    )


@app.route("/admin/orders/<int:order_id>/payment", methods=("POST",))
@admin_required
def admin_update_payment(order_id):
    validate_csrf()
    if not require_admin_management_key():
        return redirect(url_for("admin_dashboard"))
    action = request.form.get("action")
    order = db.session.get(Order, order_id)
    if order is None:
        abort(404)

    item_rows = OrderItem.query.filter_by(order_id=order_id).all()
    product_ids = [item.product_id for item in item_rows]
    products = Product.query.filter(Product.id.in_(product_ids)).all() if product_ids else []

    if action == "mark_paid":
        if order.status == "completed" and order.payment_status == "paid":
            flash("Đơn hàng này đã được xác nhận thanh toán trước đó.", "info")
            return redirect(url_for("admin_dashboard"))
        if order.status == "cancelled" or order.payment_status == "cancelled":
            flash("Không thể duyệt thanh toán cho đơn hàng đã bị hủy. Tài khoản có thể đã được mở bán lại.", "danger")
            return redirect(url_for("admin_dashboard"))
        if order.status != "awaiting_payment" or order.payment_status != "pending":
            flash("Trạng thái đơn hàng không hợp lệ để xác nhận thanh toán.", "danger")
            return redirect(url_for("admin_dashboard"))

        # Verify no products in this order were already sold in another completed order
        for product in products:
            if product.stock_status == "sold":
                other_sale = (
                    db.session.query(OrderItem)
                    .join(Order, Order.id == OrderItem.order_id)
                    .filter(
                        OrderItem.product_id == product.id,
                        Order.id != order.id,
                        Order.payment_status == "paid",
                    )
                    .first()
                )
                if other_sale:
                    flash(
                        f"Lỗi xung đột tồn kho: Tài khoản '{product.title}' đã bán hoàn tất trong đơn #{other_sale.order_id}!",
                        "danger",
                    )
                    return redirect(url_for("admin_dashboard"))

        order.status = "completed"
        order.payment_status = "paid"
        order.updated_at = datetime.now()
        for transaction in Transaction.query.filter_by(order_id=order_id).all():
            transaction.status = "paid"
        for product in products:
            product.stock_status = "sold"
            product.updated_at = datetime.now()
        db.session.commit()
        flash("Đã xác nhận thanh toán thành công. Thông tin tài khoản đã sẵn sàng bàn giao cho người mua.", "success")

    elif action == "cancel":
        if order.status == "cancelled" and order.payment_status == "cancelled":
            flash("Đơn hàng này đã bị hủy trước đó.", "info")
            return redirect(url_for("admin_dashboard"))
        if order.status == "completed" and order.payment_status == "paid":
            flash("Không thể hủy đơn hàng đã thanh toán thành công để tránh làm sai lệch kho tài khoản đã bàn giao.", "danger")
            return redirect(url_for("admin_dashboard"))
        if order.status != "awaiting_payment" or order.payment_status != "pending":
            flash("Chỉ có thể hủy đơn hàng đang chờ thanh toán.", "danger")
            return redirect(url_for("admin_dashboard"))

        order.status = "cancelled"
        order.payment_status = "cancelled"
        order.updated_at = datetime.now()
        for transaction in Transaction.query.filter_by(order_id=order_id).all():
            transaction.status = "cancelled"
        for product in products:
            if product.stock_status == "reserved":
                product.stock_status = "available"
                product.updated_at = datetime.now()
        db.session.commit()
        flash("Đơn hàng đã bị hủy và các tài khoản game đã được đưa trở lại kho.", "success")
    else:
        flash("Hành động không hợp lệ.", "danger")

    return redirect(url_for("admin_dashboard"))


@app.route("/admin/users/create", methods=("POST",))
@admin_required
def admin_create_user():
    validate_csrf()
    if not require_admin_management_key():
        return redirect(url_for("admin_dashboard"))
    full_name = request.form.get("full_name", "").strip()
    email = normalize_email(request.form.get("email"))
    password = request.form.get("password", "")
    role = request.form.get("role", "customer")

    errors = []
    if role not in VALID_USER_ROLE:
        errors.append("Vai trò người dùng không hợp lệ.")
    errors.extend(validate_full_name(full_name))
    errors.extend(validate_email(email))
    errors.extend(validate_password_strength(password))

    if User.query.filter_by(email=email).first():
        errors.append("Email này đã tồn tại trong hệ thống.")

    if errors:
        for error in errors:
            flash(error, "danger")
        return redirect(url_for("admin_dashboard"))

    user = User(
        full_name=full_name,
        email=email,
        password_hash=generate_password_hash(password),
        role=role,
    )
    db.session.add(user)
    db.session.commit()
    flash("Đã tạo tài khoản người dùng mới.", "success")
    return redirect(url_for("admin_dashboard"))


@app.route("/admin/users/<int:user_id>/reset-password", methods=("POST",))
@admin_required
def admin_reset_password(user_id):
    validate_csrf()
    if not require_admin_management_key():
        return redirect(url_for("admin_dashboard"))
    new_password = request.form.get("new_password", "")
    errors = validate_password_strength(new_password)
    if errors:
        for error in errors:
            flash(error, "danger")
        return redirect(url_for("admin_dashboard"))

    user = db.session.get(User, user_id)
    if user is None:
        abort(404)

    user.password_hash = generate_password_hash(new_password)
    db.session.commit()
    flash(f"Đã đặt lại mật khẩu cho {user.email}.", "success")
    return redirect(url_for("admin_dashboard"))


@app.route("/admin/products/<int:product_id>/delete", methods=("POST",))
@admin_required
def admin_product_delete(product_id):
    validate_csrf()
    if not require_admin_management_key():
        return redirect(url_for("admin_dashboard"))
    product = db.session.get(Product, product_id)
    if product is None:
        abort(404)

    if product.stock_status == "reserved":
        flash("Acc này đang được giữ chỗ trong một đơn hàng chờ thanh toán. Không thể xóa.", "warning")
        return redirect(url_for("admin_dashboard"))

    linked_orders = OrderItem.query.filter_by(product_id=product_id).count()
    if linked_orders > 0:
        flash(
            "Acc này đã phát sinh giao dịch nên không thể xóa cứng. Bạn có thể chuyển trạng thái sold để ẩn bán.",
            "warning",
        )
        return redirect(url_for("admin_dashboard"))

    db.session.delete(product)
    db.session.commit()
    flash(f"Đã xóa sản phẩm {product.title}.", "success")
    return redirect(url_for("admin_dashboard"))


@app.route("/api/v1/health")
def api_health():
    return jsonify(
        {
            "ok": True,
            "status": "healthy",
            "service": "shopacc",
            "timestamp": datetime.now().isoformat() + "Z",
        }
    )


@app.route("/api/v1/segments")
def api_segments():
    return jsonify({"ok": True, "segments": SEGMENTS})


@app.route("/api/v1/products")
def api_products():
    include_all = request.args.get("include_all") == "1" and g.user and g.user["role"] == "admin"
    filter_state, errors = build_product_filter_state(request.args, strict=True)
    if errors:
        return api_error("Bộ lọc sản phẩm chưa hợp lệ.", status_code=400, details=errors)

    base_query = Product.query
    if not include_all:
        base_query = base_query.filter(Product.stock_status == "available")

    if filter_state["game"] != "all":
        has_game = base_query.filter(Product.game == filter_state["game"]).first()
        if has_game is None:
            filter_state["game"] = "all"

    query = apply_product_filters(base_query, filter_state)

    page = parse_positive_int(request.args.get("page"), 1)
    per_page = min(parse_positive_int(request.args.get("per_page"), 20), 80)
    pagination = query.paginate(page=page, per_page=per_page, error_out=False)

    return jsonify(
        {
            "ok": True,
            "items": [product_to_dict(product) for product in pagination.items],
            "pagination": {
                "page": page,
                "per_page": per_page,
                "total": pagination.total,
                "pages": pagination.pages,
                "has_next": pagination.has_next,
                "has_prev": pagination.has_prev,
            },
            "filters": {
                "q": filter_state["q"],
                "segment": filter_state["segment"],
                "game": filter_state["game"],
                "min_price": filter_state["min_price"],
                "max_price": filter_state["max_price"],
                "sort": filter_state["sort"],
            },
        }
    )


@app.route("/api/v1/products/<int:product_id>")
def api_product_detail(product_id):
    product = db.session.get(Product, product_id)
    if product is None:
        return api_error("Không tìm thấy sản phẩm.", status_code=404)

    is_admin = g.user and g.user.get("role") == "admin"
    if product.stock_status != "available" and not is_admin:
        return api_error("Sản phẩm này hiện không mở bán.", status_code=404)

    sold_count = OrderItem.query.filter_by(product_id=product.id).count()
    payload = product_to_dict(product)
    payload["sold_count"] = sold_count
    payload["segment_label"] = segment_label(product.segment)
    return jsonify({"ok": True, "item": payload})


@app.route("/api/v1/me/orders")
@api_login_required
def api_my_orders():
    limit = min(parse_positive_int(request.args.get("limit"), 20), 100)
    user_id = g.user["id"]

    rows = (
        db.session.query(Order, func.count(OrderItem.id).label("item_count"))
        .outerjoin(OrderItem, OrderItem.order_id == Order.id)
        .filter(Order.user_id == user_id)
        .group_by(Order.id)
        .order_by(Order.created_at.desc())
        .limit(limit)
        .all()
    )

    items = []
    for order, item_count in rows:
        row = order_to_dict(order)
        row["item_count"] = int(item_count or 0)
        items.append(row)
    return jsonify({"ok": True, "items": items, "count": len(items)})


@app.route("/api/v1/me/transactions")
@api_login_required
def api_my_transactions():
    limit = min(parse_positive_int(request.args.get("limit"), 20), 100)
    user_id = g.user["id"]

    rows = (
        db.session.query(Transaction, Order.order_code)
        .join(Order, Order.id == Transaction.order_id)
        .filter(Transaction.user_id == user_id)
        .order_by(Transaction.created_at.desc())
        .limit(limit)
        .all()
    )

    items = []
    for transaction, order_code in rows:
        row = transaction_to_dict(transaction)
        row["order_code"] = order_code
        items.append(row)
    return jsonify({"ok": True, "items": items, "count": len(items)})


@app.route("/api/v1/admin/overview")
@api_admin_required
def api_admin_overview():
    month_key = datetime.now().strftime("%Y-%m")
    paid_orders = Order.query.filter_by(payment_status="paid").count()
    total_orders = Order.query.count()

    pending_orders_rows = (
        db.session.query(Order.order_code, User.full_name, Order.total_amount, Order.created_at)
        .join(User, User.id == Order.user_id)
        .filter(Order.payment_status == "pending")
        .order_by(Order.created_at.desc())
        .limit(15)
        .all()
    )

    return jsonify(
        {
            "ok": True,
            "stats": {
                "users": User.query.count(),
                "products_available": Product.query.filter_by(stock_status="available").count(),
                "products_reserved": Product.query.filter_by(stock_status="reserved").count(),
                "products_sold": Product.query.filter_by(stock_status="sold").count(),
                "pending_orders": Order.query.filter_by(payment_status="pending").count(),
                "pending_transactions": Transaction.query.filter_by(status="pending").count(),
                "revenue_total": (
                    db.session.query(func.coalesce(func.sum(Order.total_amount), 0))
                    .filter(Order.payment_status == "paid")
                    .scalar()
                    or 0
                ),
                "revenue_month": (
                    db.session.query(func.coalesce(func.sum(Order.total_amount), 0))
                    .filter(
                        Order.payment_status == "paid",
                        func.strftime("%Y-%m", Order.created_at) == month_key,
                    )
                    .scalar()
                    or 0
                ),
                "completion_rate": round((paid_orders / total_orders) * 100, 1) if total_orders else 0,
            },
            "pending_orders": [
                {
                    "order_code": order_code,
                    "full_name": full_name,
                    "total_amount": total_amount,
                    "created_at": datetime_to_text(created_at),
                }
                for order_code, full_name, total_amount, created_at in pending_orders_rows
            ],
        }
    )


with app.app_context():
    ensure_database()


if __name__ == "__main__":
    app.run(debug=app.config["DEBUG"])
