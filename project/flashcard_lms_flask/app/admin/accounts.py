
from math import ceil

from flask import abort, current_app, flash, redirect, render_template, request, url_for
from flask_login import current_user
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from app.extensions import db
from .blueprint import admin_bp
from .common import admin_required


# =========================================
# CẤU HÌNH QUẢN LÝ TÀI KHOẢN
# =========================================

# Số tài khoản hiển thị trên mỗi trang.
PER_PAGE = 10

# Các trạng thái tài khoản hợp lệ.
VALID_ACCOUNT_STATUSES = {
    "ACTIVE",
    "LOCKED",
    "DEACTIVATED",
}

# =========================================
# CHỨC NĂNG 1: DANH SÁCH TÀI KHOẢN
# =========================================

@admin_bp.get("/accounts")
@admin_required
def accounts():
    """Hiển thị, tìm kiếm, lọc và phân trang danh sách tài khoản."""

    # 1. Lấy từ khóa tìm kiếm và điều kiện lọc từ URL.
    keyword = request.args.get("q", "").strip()[:100]
    role_filter = request.args.get("role", "").strip().upper()
    status_filter = request.args.get("status", "").strip().upper()

    # 2. Lấy số trang hiện tại.
    try:
        page = int(request.args.get("page", 1))
    except (TypeError, ValueError):
        page = 1
    page = max(page, 1)

    # 3. Lấy danh sách vai trò từ Database để hiển thị bộ lọc.
    role_rows = db.session.execute(
        text("""
            SELECT role_id, role_name, description
            FROM roles
            ORDER BY
                CASE role_name
                    WHEN 'ADMIN' THEN 1
                    WHEN 'LECTURER' THEN 2
                    WHEN 'LEARNER' THEN 3
                    ELSE 4
                END
        """)
    ).mappings().all()

    roles = [dict(row) for row in role_rows]
    valid_role_names = {role["role_name"] for role in roles}

    # Chỉ chấp nhận vai trò và trạng thái tồn tại trong hệ thống.
    if role_filter not in valid_role_names:
        role_filter = ""
    if status_filter not in VALID_ACCOUNT_STATUSES:
        status_filter = ""

    # 4. Xây dựng điều kiện tìm kiếm và lọc.
    conditions = []
    params = {}

    if keyword:
        conditions.append("""
            (
                LOWER(u.full_name) LIKE :keyword
                OR LOWER(u.email) LIKE :keyword
            )
        """)
        params["keyword"] = f"%{keyword.lower()}%"

    if role_filter:
        conditions.append("r.role_name = :role_name")
        params["role_name"] = role_filter

    if status_filter:
        conditions.append("u.account_status = :account_status")
        params["account_status"] = status_filter

    where_clause = ""
    if conditions:
        where_clause = "WHERE " + " AND ".join(conditions)

    # 5. Thống kê tổng số tài khoản theo trạng thái.
    stats_row = db.session.execute(
        text("""
            SELECT
                COUNT(*) AS total_accounts,
                COALESCE(SUM(account_status = 'ACTIVE'), 0) AS active_accounts,
                COALESCE(SUM(account_status = 'LOCKED'), 0) AS locked_accounts,
                COALESCE(SUM(account_status = 'DEACTIVATED'), 0) AS deactivated_accounts
            FROM users
        """)
    ).mappings().one()

    stats = dict(stats_row)

    # 6. Đếm số tài khoản phù hợp với điều kiện tìm kiếm.
    total_filtered = db.session.execute(
        text(f"""
            SELECT COUNT(*)
            FROM users u
            JOIN roles r ON r.role_id = u.role_id
            {where_clause}
        """),
        params,
    ).scalar_one()

    # Tính tổng số trang và bảo đảm trang hiện tại hợp lệ.
    total_pages = max(1, ceil(total_filtered / PER_PAGE))
    page = min(page, total_pages)
    offset = (page - 1) * PER_PAGE

    # 7. Lấy danh sách tài khoản cần hiển thị.
    account_rows = db.session.execute(
        text(f"""
            SELECT
                u.user_id,
                u.full_name,
                u.email,
                u.avatar_url,
                u.account_status,
                u.registered_at,
                r.role_id,
                r.role_name
            FROM users u
            JOIN roles r ON r.role_id = u.role_id
            {where_clause}
            ORDER BY u.registered_at DESC, u.user_id DESC
            LIMIT :limit OFFSET :offset
        """),
        {
            **params,
            "limit": PER_PAGE,
            "offset": offset,
        },
    ).mappings().all()

    accounts_list = [dict(row) for row in account_rows]

    # 8. Tính vị trí bản ghi đầu tiên và cuối cùng trên trang.
    start_number = offset + 1 if total_filtered > 0 else 0
    end_number = min(offset + PER_PAGE, total_filtered)

    # Gửi dữ liệu sang giao diện danh sách tài khoản.
    return render_template(
        "admin/accounts.html",
        accounts=accounts_list,
        roles=roles,
        stats=stats,
        keyword=keyword,
        role_filter=role_filter,
        status_filter=status_filter,
        page=page,
        total_pages=total_pages,
        total_filtered=total_filtered,
        start_number=start_number,
        end_number=end_number,
    )


# =========================================
# CHỨC NĂNG 2: XEM CHI TIẾT TÀI KHOẢN
# =========================================

@admin_bp.get("/accounts/<int:user_id>")
@admin_required
def account_detail(user_id):
    """Hiển thị thông tin chi tiết của một tài khoản."""

    account_row = db.session.execute(
        text("""
            SELECT
                u.user_id,
                u.full_name,
                u.email,
                u.avatar_url,
                u.account_status,
                u.registered_at,
                u.updated_at,
                r.role_id,
                r.role_name,
                r.description AS role_description
            FROM users u
            JOIN roles r ON r.role_id = u.role_id
            WHERE u.user_id = :user_id
            LIMIT 1
        """),
        {"user_id": user_id},
    ).mappings().first()

    # Nếu không tìm thấy tài khoản thì trả về trang lỗi 404.
    if not account_row:
        abort(404)

    account = dict(account_row)

    return render_template(
        "admin/account_detail.html",
        account=account,
    )


# =========================================
# CHỨC NĂNG 3: KHÓA VÀ MỞ KHÓA TÀI KHOẢN
# =========================================

@admin_bp.post("/accounts/<int:user_id>/toggle-status")
@admin_required
def toggle_account_status(user_id):
    """Khóa hoặc mở khóa tài khoản theo yêu cầu của Admin."""

    # Xác định quay lại trang danh sách hay trang chi tiết.
    return_to_detail = request.form.get("return_to") == "detail"

    def redirect_after_action():
        """Chuyển Admin về trang trước đó sau khi xử lý."""
        if return_to_detail:
            return redirect(
                url_for("admin.account_detail", user_id=user_id)
            )
        return redirect(url_for("admin.accounts"))

    try:
        # 1. Khóa các bản ghi Admin đang hoạt động để bảo vệ
        # Admin cuối cùng và hạn chế xung đột khi xử lý đồng thời.
        active_admin_ids = db.session.execute(
            text("""
                SELECT u.user_id
                FROM users u
                JOIN roles r ON r.role_id = u.role_id
                WHERE r.role_name = 'ADMIN'
                  AND u.account_status = 'ACTIVE'
                ORDER BY u.user_id
                FOR UPDATE
            """)
        ).scalars().all()

        # 2. Lấy thông tin tài khoản cần khóa hoặc mở khóa.
        account_row = db.session.execute(
            text("""
                SELECT
                    u.user_id,
                    u.full_name,
                    u.account_status,
                    r.role_name
                FROM users u
                JOIN roles r ON r.role_id = u.role_id
                WHERE u.user_id = :user_id
                LIMIT 1
                FOR UPDATE
            """),
            {"user_id": user_id},
        ).mappings().first()

        # Không tìm thấy tài khoản cần xử lý.
        if not account_row:
            db.session.rollback()
            abort(404)

        account = dict(account_row)

        # 3. Không cho Admin tự khóa tài khoản đang đăng nhập.
        if (
            account["account_status"] == "ACTIVE"
            and int(account["user_id"]) == int(current_user.user_id)
        ):
            db.session.rollback()
            flash("Bạn không thể khóa tài khoản đang đăng nhập.", "danger")
            return redirect_after_action()

        # 4. Không cho khóa Admin cuối cùng còn hoạt động.
        if (
            account["account_status"] == "ACTIVE"
            and account["role_name"] == "ADMIN"
            and len(active_admin_ids) <= 1
        ):
            db.session.rollback()
            flash("Không thể khóa Admin cuối cùng còn hoạt động.", "danger")
            return redirect_after_action()

        # 5. Xác định trạng thái mới và loại thông báo.
        if account["account_status"] == "ACTIVE":
            new_status = "LOCKED"
            success_message = f"Đã khóa tài khoản {account['full_name']}."
            success_category = "danger"

        elif account["account_status"] == "LOCKED":
            new_status = "ACTIVE"
            success_message = f"Đã mở khóa tài khoản {account['full_name']}."
            success_category = "success"

        else:
            # Không cho phép dùng thao tác này với tài khoản đã vô hiệu hóa.
            db.session.rollback()
            flash(
                "Tài khoản đã vô hiệu hóa, không thể khóa hoặc mở khóa bằng thao tác này.",
                "warning",
            )
            return redirect_after_action()

        # 6. Cập nhật trạng thái tài khoản trong Database.
        db.session.execute(
            text("""
                UPDATE users
                SET account_status = :new_status
                WHERE user_id = :user_id
            """),
            {
                "new_status": new_status,
                "user_id": user_id,
            },
        )

        # 7. Lưu thay đổi vào MySQL.
        db.session.commit()
        flash(success_message, success_category)

    except SQLAlchemyError:
        # Nếu có lỗi Database thì hoàn tác toàn bộ giao dịch.
        db.session.rollback()
        current_app.logger.exception(
            "Lỗi khi khóa hoặc mở khóa tài khoản user_id=%s",
            user_id,
        )
        flash(
            "Không thể cập nhật trạng thái tài khoản. Vui lòng thử lại.",
            "danger",
        )

    return redirect_after_action()
