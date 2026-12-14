# Xử lý mua gói AI và thanh toán MoMo Demo.

import uuid
import calendar

from datetime import datetime

from flask import (
    abort,
    current_app,
    flash,
    redirect,
    render_template,
    request,
    url_for,
)
from flask_login import current_user
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from app.extensions import db

from .blueprint import learner_bp
from app.billing.common import billing_user_required


# ==========================================
# HÀM HỖ TRỢ TÍNH THỜI HẠN GÓI
# ==========================================

def add_months(value, months):
    """
    Cộng số tháng vào một ngày.

    Xử lý các trường hợp cuối tháng, ví dụ:
    31/01 + 1 tháng = 28/02 hoặc 29/02.
    """

    month_index = value.month - 1 + months

    year = value.year + month_index // 12
    month = month_index % 12 + 1

    day = min(
        value.day,
        calendar.monthrange(year, month)[1]
    )

    return value.replace(
        year=year,
        month=month,
        day=day
    )


# ==========================================
# 1. HIỂN THỊ DANH SÁCH GÓI AI
# ==========================================

@learner_bp.get("/ai-packages")
@billing_user_required
def ai_packages():

    try:
        rows = db.session.execute(
            text("""
                SELECT
                    package_id,
                    package_name,
                    description,
                    duration_months,
                    price
                FROM ai_packages
                WHERE status = 'ACTIVE'
                ORDER BY duration_months ASC
            """)
        ).mappings().all()

        packages = []

        for row in rows:
            package = dict(row)

            # Tạo khóa riêng cho mỗi lần gửi yêu cầu mua gói.
            package["checkout_key"] = uuid.uuid4().hex

            # Lấy hạn mức của gói.
            limits = db.session.execute(
                text("""
                    SELECT
                        feature_code,
                        quota_amount,
                        quota_unit,
                        reset_period
                    FROM ai_package_limits
                    WHERE package_id = :package_id
                    ORDER BY feature_code
                """),
                {"package_id": package["package_id"]},
            ).mappings().all()

            package["limits"] = [
                dict(limit)
                for limit in limits
            ]

            packages.append(package)

        # Chọn giao diện theo vai trò tài khoản
        template = (
            "billing/ai_packages_learner.html"
            if current_user.role_name == "LEARNER"
            else "billing/ai_packages_lecturer.html"
        )

        return render_template(
            template,
            packages=packages
        )

    except SQLAlchemyError:
        db.session.rollback()

        current_app.logger.exception(
            "Không thể tải danh sách gói AI."
        )

        flash(
            "Không thể tải danh sách gói AI. Vui lòng thử lại.",
            "danger"
        )

        return redirect(url_for("learner.dashboard"))


# ==========================================
# 2. TẠO YÊU CẦU MUA GÓI
# ==========================================

@learner_bp.post("/ai-packages/<int:package_id>/checkout")
@billing_user_required
def create_ai_checkout(package_id):

    user_id = current_user.user_id

    idempotency_key = request.form.get(
        "idempotency_key",
        ""
    ).strip()

    if not idempotency_key or len(idempotency_key) > 150:
        flash(
            "Yêu cầu mua gói không hợp lệ. Vui lòng tải lại trang.",
            "danger"
        )
        return redirect(url_for("learner.ai_packages"))

    try:
        # Khóa tài khoản trong transaction để tránh
        # tạo giao dịch đồng thời cho cùng một tài khoản.
        user_exists = db.session.execute(
            text("""
                SELECT user_id
                FROM users
                WHERE user_id = :user_id
                FOR UPDATE
            """),
            {"user_id": user_id},
        ).scalar_one_or_none()

        if user_exists is None:
            db.session.rollback()
            abort(404)

        # Kiểm tra khóa chống gửi trùng.
        existing_payment = db.session.execute(
            text("""
                SELECT p.payment_id
                FROM payments AS p
                JOIN ai_subscriptions AS s
                  ON s.subscription_id = p.subscription_id
                WHERE p.idempotency_key = :idempotency_key
                  AND s.user_id = :user_id
                LIMIT 1
            """),
            {
                "idempotency_key": idempotency_key,
                "user_id": user_id,
            },
        ).scalar_one_or_none()

        if existing_payment:
            db.session.rollback()

            return redirect(
                url_for(
                    "learner.demo_payment",
                    payment_id=existing_payment
                )
            )

        # Lấy thông tin và giá gói trực tiếp từ Database.
        package = db.session.execute(
            text("""
                SELECT
                    package_id,
                    package_name,
                    duration_months,
                    price
                FROM ai_packages
                WHERE package_id = :package_id
                  AND status = 'ACTIVE'
                LIMIT 1
            """),
            {"package_id": package_id},
        ).mappings().first()

        if not package:
            db.session.rollback()

            flash(
                "Gói AI không tồn tại hoặc đã ngừng hoạt động.",
                "warning"
            )

            return redirect(url_for("learner.ai_packages"))

        # Tạo đăng ký gói ở trạng thái chờ thanh toán.
        subscription_result = db.session.execute(
            text("""
                INSERT INTO ai_subscriptions (
                    user_id,
                    package_id,
                    status,
                    starts_at,
                    ends_at
                )
                VALUES (
                    :user_id,
                    :package_id,
                    'PENDING_PAYMENT',
                    NULL,
                    NULL
                )
            """),
            {
                "user_id": user_id,
                "package_id": package_id,
            },
        )

        subscription_id = subscription_result.lastrowid

        # Tạo giao dịch MoMo Demo.
        payment_result = db.session.execute(
            text("""
                INSERT INTO payments (
                    subscription_id,
                    amount,
                    currency_code,
                    payment_method,
                    payment_gateway,
                    gateway_transaction_id,
                    idempotency_key,
                    status,
                    paid_at
                )
                VALUES (
                    :subscription_id,
                    :amount,
                    'VND',
                    'MOMO',
                    'MOMO_DEMO',
                    NULL,
                    :idempotency_key,
                    'PENDING',
                    NULL
                )
            """),
            {
                "subscription_id": subscription_id,
                "amount": package["price"],
                "idempotency_key": idempotency_key,
            },
        )

        payment_id = payment_result.lastrowid

        # Chỉ lưu khi tạo thành công cả hai bản ghi.
        db.session.commit()

        return redirect(
            url_for(
                "learner.demo_payment",
                payment_id=payment_id
            )
        )

    except SQLAlchemyError:
        db.session.rollback()

        current_app.logger.exception(
            "Không thể tạo giao dịch AI cho user_id=%s",
            user_id
        )

        flash(
            "Không thể tạo yêu cầu thanh toán. Vui lòng thử lại.",
            "danger"
        )

        return redirect(url_for("learner.ai_packages"))


# ==========================================
# 3. HIỂN THỊ CHI TIẾT GIAO DỊCH
# ==========================================

@learner_bp.get("/payments/<int:payment_id>")
@billing_user_required
def demo_payment(payment_id):

    try:
        payment = db.session.execute(
            text("""
                SELECT
                    p.payment_id,
                    p.amount,
                    p.currency_code,
                    p.payment_method,
                    p.payment_gateway,
                    p.gateway_transaction_id,
                    p.status AS payment_status,
                    p.paid_at,
                    p.created_at,

                    s.subscription_id,
                    s.status AS subscription_status,
                    s.starts_at,
                    s.ends_at,

                    ap.package_name,
                    ap.duration_months

                FROM payments AS p

                JOIN ai_subscriptions AS s
                  ON s.subscription_id = p.subscription_id

                JOIN ai_packages AS ap
                  ON ap.package_id = s.package_id

                WHERE p.payment_id = :payment_id
                  AND s.user_id = :user_id

                LIMIT 1
            """),
            {
                "payment_id": payment_id,
                "user_id": current_user.user_id,
            },
        ).mappings().first()

        if not payment:
            abort(404)

        # Chọn giao diện thanh toán theo vai trò tài khoản
        template = (
            "billing/demo_payment_learner.html"
            if current_user.role_name == "LEARNER"
            else "billing/demo_payment_lecturer.html"
        )

        return render_template(
            template,
            payment=dict(payment)
        )

    except SQLAlchemyError:
        db.session.rollback()

        current_app.logger.exception(
            "Không thể tải giao dịch #%s",
            payment_id
        )

        flash(
            "Không thể tải thông tin thanh toán.",
            "danger"
        )

        return redirect(url_for("learner.ai_packages"))


# ==========================================
# 4. XỬ LÝ KẾT QUẢ THANH TOÁN MÔ PHỎNG
# ==========================================

@learner_bp.post("/payments/<int:payment_id>/simulate")
@billing_user_required
def simulate_momo_payment(payment_id):

    user_id = current_user.user_id

    result_status = request.form.get("result", "").strip().upper()

    allowed_results = {
        "SUCCESS",
        "FAILED",
        "CANCELLED",
    }

    if result_status not in allowed_results:
        abort(400)

    try:
        # Khóa tài khoản để tuần tự hóa các giao dịch
        # của cùng một người dùng.
        db.session.execute(
            text("""
                SELECT user_id
                FROM users
                WHERE user_id = :user_id
                FOR UPDATE
            """),
            {"user_id": user_id},
        ).scalar_one_or_none()

        # Khóa và xác thực giao dịch thuộc người dùng hiện tại.
        payment = db.session.execute(
            text("""
                SELECT
                    p.payment_id,
                    p.subscription_id,
                    p.status AS payment_status,
                    s.status AS subscription_status,
                    s.package_id

                FROM payments AS p

                JOIN ai_subscriptions AS s
                  ON s.subscription_id = p.subscription_id

                WHERE p.payment_id = :payment_id
                  AND s.user_id = :user_id

                LIMIT 1
                FOR UPDATE
            """),
            {
                "payment_id": payment_id,
                "user_id": user_id,
            },
        ).mappings().first()

        if not payment:
            db.session.rollback()
            abort(404)

        # Chỉ giao dịch PENDING mới được xử lý.
        if payment["payment_status"] != "PENDING":
            db.session.rollback()

            flash(
                "Giao dịch này đã được xử lý trước đó.",
                "warning"
            )

            return redirect(
                url_for(
                    "learner.demo_payment",
                    payment_id=payment_id
                )
            )

        if payment["subscription_status"] != "PENDING_PAYMENT":
            db.session.rollback()

            flash(
                "Đăng ký gói không ở trạng thái chờ thanh toán.",
                "warning"
            )

            return redirect(
                url_for(
                    "learner.demo_payment",
                    payment_id=payment_id
                )
            )

        # ------------------------------------------
        # TRƯỜNG HỢP THANH TOÁN THÀNH CÔNG
        # ------------------------------------------

        if result_status == "SUCCESS":

            # Dùng giờ MySQL làm mốc thống nhất.
            now = db.session.execute(
                text("SELECT NOW()")
            ).scalar_one()

            # Tìm thời điểm kết thúc xa nhất của các gói
            # ACTIVE hoặc SCHEDULED còn hiệu lực.
            last_subscription_end = db.session.execute(
                text("""
                    SELECT MAX(ends_at)
                    FROM ai_subscriptions
                    WHERE user_id = :user_id
                      AND status IN ('ACTIVE', 'SCHEDULED')
                      AND ends_at > :now
                """),
                {
                    "user_id": user_id,
                    "now": now,
                },
            ).scalar_one_or_none()

            if last_subscription_end:
                # Có gói hiện tại hoặc gói được xếp lịch:
                # gói mới sẽ bắt đầu sau gói cũ.
                starts_at = last_subscription_end
                subscription_status = "SCHEDULED"

            else:
                # Chưa có gói còn hiệu lực.
                starts_at = now
                subscription_status = "ACTIVE"

            # Lấy thời hạn của gói.
            duration_months = db.session.execute(
                text("""
                    SELECT duration_months
                    FROM ai_packages
                    WHERE package_id = :package_id
                """),
                {"package_id": payment["package_id"]},
            ).scalar_one()

            ends_at = add_months(
                starts_at,
                duration_months
            )

            # Kích hoạt hoặc xếp lịch đăng ký.
            db.session.execute(
                text("""
                    UPDATE ai_subscriptions
                    SET
                        status = :status,
                        starts_at = :starts_at,
                        ends_at = :ends_at,
                        updated_at = NOW()
                    WHERE subscription_id = :subscription_id
                      AND status = 'PENDING_PAYMENT'
                """),
                {
                    "status": subscription_status,
                    "starts_at": starts_at,
                    "ends_at": ends_at,
                    "subscription_id": payment["subscription_id"],
                },
            )

            # Mã giao dịch được tạo bởi mô phỏng nội bộ,
            # không phải mã giao dịch thật của MoMo.
            gateway_transaction_id = (
                "MOMO-DEMO-" + uuid.uuid4().hex
            )

            db.session.execute(
                text("""
                    UPDATE payments
                    SET
                        status = 'SUCCESS',
                        paid_at = NOW(),
                        gateway_transaction_id = :gateway_transaction_id,
                        updated_at = NOW()
                    WHERE payment_id = :payment_id
                      AND status = 'PENDING'
                """),
                {
                    "gateway_transaction_id": gateway_transaction_id,
                    "payment_id": payment_id,
                },
            )

            success_message = (
                "Thanh toán mô phỏng thành công. "
                "Gói AI đã được "
                + (
                    "kích hoạt."
                    if subscription_status == "ACTIVE"
                    else "xếp lịch sau gói hiện tại."
                )
            )

            success_category = "success"

        # ------------------------------------------
        # TRƯỜNG HỢP THẤT BẠI HOẶC HỦY
        # ------------------------------------------

        else:

            db.session.execute(
                text("""
                    UPDATE payments
                    SET
                        status = :status,
                        updated_at = NOW()
                    WHERE payment_id = :payment_id
                      AND status = 'PENDING'
                """),
                {
                    "status": result_status,
                    "payment_id": payment_id,
                },
            )

            # Không cấp quyền AI.
            db.session.execute(
                text("""
                    UPDATE ai_subscriptions
                    SET
                        status = 'CANCELLED',
                        cancelled_at = NOW(),
                        updated_at = NOW()
                    WHERE subscription_id = :subscription_id
                      AND status = 'PENDING_PAYMENT'
                """),
                {
                    "subscription_id": payment["subscription_id"],
                },
            )

            success_message = (
                "Đã mô phỏng thanh toán thất bại."
                if result_status == "FAILED"
                else "Bạn đã hủy giao dịch thanh toán."
            )

            success_category = (
                "danger"
                if result_status == "FAILED"
                else "warning"
            )

        # Cập nhật giao dịch và đăng ký trong một transaction.
        db.session.commit()

        flash(
            success_message,
            success_category
        )

    except SQLAlchemyError:
        db.session.rollback()

        current_app.logger.exception(
            "Không thể xử lý giao dịch MoMo Demo #%s",
            payment_id
        )

        flash(
            "Không thể xử lý giao dịch. Vui lòng thử lại.",
            "danger"
        )

    return redirect(
        url_for(
            "learner.demo_payment",
            payment_id=payment_id
        )
    )
