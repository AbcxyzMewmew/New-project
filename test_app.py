import os
import unittest
import uuid
from datetime import datetime
from werkzeug.security import generate_password_hash
from main import (
    app,
    db,
    User,
    Product,
    Order,
    OrderItem,
    Transaction,
    AdminSetting,
    PAYMENT_METHODS,
    ADMIN_MANAGEMENT_KEY,
)

class ShopAccFullFlowTestCase(unittest.TestCase):
    def setUp(self):
        app.config["TESTING"] = True
        self.client = app.test_client()
        self.app_context = app.app_context()
        self.app_context.push()

    def tearDown(self):
        self.app_context.pop()

    def get_csrf_token(self):
        with self.client.session_transaction() as sess:
            token = sess.get("_csrf_token")
            if not token:
                token = "test-csrf-token"
                sess["_csrf_token"] = token
            return token

    def test_01_public_routes_render(self):
        # Home
        resp = self.client.get("/")
        self.assertEqual(resp.status_code, 200)
        content = resp.get_data(as_text=True)
        self.assertIn("ShopAcc", content)
        self.assertIn("Phân Khúc Giá", content)
        self.assertIn("Danh Sách Tài Khoản Đang Mở Bán", content)

        # Login & Register
        resp_login = self.client.get("/login")
        self.assertEqual(resp_login.status_code, 200)
        resp_reg = self.client.get("/register")
        self.assertEqual(resp_reg.status_code, 200)

        # 404 error page
        resp_404 = self.client.get("/route-khong-ton-tai")
        self.assertEqual(resp_404.status_code, 404)
        self.assertIn("404", resp_404.get_data(as_text=True))

    def test_02_sandbox_disabled_in_prod_and_default(self):
        self.assertNotIn("sandbox", PAYMENT_METHODS)

    def test_03_customer_registration_and_checkout_flow(self):
        # 1. Create a test product
        prod = Product(
            title="Test Valo Rank Immortal",
            game="Valorant",
            description="Acc test an toan",
            price=1500000,
            segment="1m-3m",
            rank_label="Immortal",
            skins=15,
            server_name="APAC",
            security_info="Email trang",
            stock_status="available",
            featured=1,
            visual_style="linear-gradient(135deg, #111, #222)",
            account_details="User: test_riot_acc | Pass: Secret@2026",
        )
        db.session.add(prod)
        db.session.commit()
        prod_id = prod.id

        # 2. Register a customer
        email = f"customer_{prod_id}@test.local"
        self.client.get("/register") # init session
        csrf = self.get_csrf_token()

        reg_resp = self.client.post(
            "/register",
            data={
                "_csrf_token": csrf,
                "full_name": "Test Customer",
                "email": email,
                "password": "Password@2026!",
                "confirm_password": "Password@2026!",
            },
            follow_redirects=True,
        )
        self.assertEqual(reg_resp.status_code, 200)
        self.assertIn("Tạo tài khoản thành công", reg_resp.get_data(as_text=True))

        # 3. Add to cart
        csrf = self.get_csrf_token()
        add_resp = self.client.post(f"/cart/add/{prod_id}", data={"_csrf_token": csrf}, follow_redirects=True)
        self.assertEqual(add_resp.status_code, 200)

        # 4. View cart
        cart_resp = self.client.get("/cart")
        self.assertEqual(cart_resp.status_code, 200)
        self.assertIn("Test Valo Rank Immortal", cart_resp.get_data(as_text=True))
        self.assertIn("1.500.000 đ", cart_resp.get_data(as_text=True))

        # 5. Try checking out with disabled sandbox -> rejected
        csrf = self.get_csrf_token()
        bad_checkout_resp = self.client.post(
            "/checkout",
            data={"_csrf_token": csrf, "payment_method": "sandbox", "buyer_note": "test"},
            follow_redirects=True,
        )
        self.assertIn("Phương thức thanh toán không hợp lệ", bad_checkout_resp.get_data(as_text=True))

        # 6. Checkout with bank_transfer
        csrf = self.get_csrf_token()
        checkout_resp = self.client.post(
            "/checkout",
            data={"_csrf_token": csrf, "payment_method": "bank_transfer", "buyer_note": "Giao nhanh"},
            follow_redirects=True,
        )
        self.assertEqual(checkout_resp.status_code, 200)
        order_page_text = checkout_resp.get_data(as_text=True)
        self.assertIn("Chi Tiết Đơn Hàng", order_page_text)
        self.assertIn("Chờ Thanh Toán", order_page_text)

        # Verify product is now reserved
        db.session.expire_all()
        prod_check = db.session.get(Product, prod_id)
        self.assertEqual(prod_check.stock_status, "reserved")

        # 7. CRITICAL SECURITY: Verify account credentials are NOT shown while unpaid!
        self.assertNotIn("test_riot_acc", order_page_text)
        self.assertNotIn("Secret@2026", order_page_text)
        self.assertIn("chỉ được hiển thị tại trang này ngay sau khi", order_page_text)

        # Get created order id
        order_row = Order.query.filter_by(payment_status="pending").order_by(Order.id.desc()).first()
        order_id = order_row.id

        # 8. Another customer cannot view this order
        other_client = app.test_client()
        other_client.get("/register")
        with other_client.session_transaction() as sess:
            other_email = f"other_{uuid.uuid4().hex[:8]}@test.local"
            other_user = User(
                full_name="Other User",
                email=other_email,
                password_hash=generate_password_hash("Pass@123456!"),
                role="customer",
            )
            db.session.add(other_user)
            db.session.commit()
            sess["user_id"] = other_user.id
        other_resp = other_client.get(f"/orders/{order_id}")
        self.assertEqual(other_resp.status_code, 404)

        # 9. Admin logs in and confirms payment
        admin_client = app.test_client()
        admin_user = User.query.filter_by(role="admin").first()
        with admin_client.session_transaction() as sess:
            sess["user_id"] = admin_user.id
            sess["_csrf_token"] = "admin-csrf"

        # Try confirm without management key -> rejected
        fail_admin_resp = admin_client.post(
            f"/admin/orders/{order_id}/payment",
            data={"_csrf_token": "admin-csrf", "action": "mark_paid", "management_key": "wrong-key"},
            follow_redirects=True,
        )
        self.assertIn("Khóa bảo mật quản trị không đúng", fail_admin_resp.get_data(as_text=True))

        # Confirm with correct management key -> success
        success_admin_resp = admin_client.post(
            f"/admin/orders/{order_id}/payment",
            data={"_csrf_token": "admin-csrf", "action": "mark_paid", "management_key": ADMIN_MANAGEMENT_KEY},
            follow_redirects=True,
        )
        self.assertEqual(success_admin_resp.status_code, 200)

        # Verify DB state
        db.session.expire_all()
        order_updated = db.session.get(Order, order_id)
        self.assertEqual(order_updated.status, "completed")
        self.assertEqual(order_updated.payment_status, "paid")
        prod_updated = db.session.get(Product, prod_id)
        self.assertEqual(prod_updated.stock_status, "sold")

        # 10. Customer now views order -> Credentials ARE securely revealed!
        customer_order_view = self.client.get(f"/orders/{order_id}")
        self.assertEqual(customer_order_view.status_code, 200)
        cust_content = customer_order_view.get_data(as_text=True)
        self.assertIn("ĐÃ THANH TOÁN", cust_content.upper())
        self.assertIn("test_riot_acc", cust_content)
        self.assertIn("Secret@2026", cust_content)

        # 11. State machine integrity: Cannot cancel already paid order!
        cancel_attempt_resp = admin_client.post(
            f"/admin/orders/{order_id}/payment",
            data={"_csrf_token": "admin-csrf", "action": "cancel", "management_key": ADMIN_MANAGEMENT_KEY},
            follow_redirects=True,
        )
        self.assertIn("Không thể hủy đơn hàng đã thanh toán", cancel_attempt_resp.get_data(as_text=True))
        db.session.expire_all()
        self.assertEqual(db.session.get(Order, order_id).status, "completed")
        self.assertEqual(db.session.get(Product, prod_id).stock_status, "sold")

    def test_04_double_selling_prevention(self):
        # Create an available product
        p = Product(
            title="Unique Solo Acc",
            game="LMHT",
            description="Chi co 1 acc",
            price=500000,
            segment="under-1m",
            rank_label="Vang",
            skins=10,
            server_name="VN",
            security_info="Clean",
            stock_status="available",
            featured=0,
            visual_style="linear-gradient(#000,#fff)",
            account_details="Login: unique123",
        )
        db.session.add(p)
        db.session.commit()
        p_id = p.id

        # Customer 1 adds to cart
        c1 = app.test_client()
        u1 = User(full_name="User One", email=f"u1_{p_id}@local.test", password_hash=generate_password_hash("Pass@12345!"), role="customer")
        db.session.add(u1)
        db.session.commit()
        with c1.session_transaction() as sess:
            sess["user_id"] = u1.id
            sess["_csrf_token"] = "c1-csrf"
            sess["cart"] = [p_id]

        # In parallel, someone else marks it reserved or sold
        Product.query.filter_by(id=p_id).update({"stock_status": "reserved"})
        db.session.commit()

        # Customer 1 tries to checkout
        checkout_resp = c1.post(
            "/checkout",
            data={"_csrf_token": "c1-csrf", "payment_method": "bank_transfer"},
            follow_redirects=True,
        )
        resp_text = checkout_resp.get_data(as_text=True)
        # Should detect that the product is no longer available
        self.assertTrue(
            ("Một số acc trong giỏ không còn sẵn" in resp_text) or ("vừa được người khác đặt mua trước" in resp_text)
        )


if __name__ == "__main__":
    unittest.main()
