from math import ceil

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

from .blueprint import admin_bp
from .common import admin_required

# =====================================================
# CẤU HÌNH CHỨC NĂNG DUYỆT YÊU CẦU GIẢNG VIÊN
# =====================================================

# Số lượng yêu cầu hiển thị trên mỗi trang.
PER_PAGE = 10

# Những trạng thái yêu cầu được phép sử dụng khi lọc.
# Các giá trị này cần thống nhất với ràng buộc CHECK
# của cột lecturer_requests.status trong MySQL.
REQUEST_STATUSES = {
    "PENDING",
    "APPROVED",
    "REJECTED",
}

# =====================================================
# CHỨC NĂNG 1: HIỂN THỊ DANH SÁCH YÊU CẦU TRỞ THÀNH GIẢNG VIÊN
# =====================================================

@admin_bp.get("/requests")
@admin_required
def lecturer_requests():
    """
    Hiển thị danh sách người dùng gửi yêu cầu trở thành Giảng viên.

    Chức năng bao gồm:
    - Tìm kiếm theo họ tên, email hoặc chuyên môn.
    - Lọc theo trạng thái yêu cầu.
    - Thống kê số lượng yêu cầu.
    - Phân trang danh sách.
    """
    # -------------------------------------------------
    # 1. LẤY THÔNG TIN TÌM KIẾM VÀ LỌC TỪ URL
    # -------------------------------------------------

    # Lấy từ khóa tìm kiếm do Admin nhập.
    # Giới hạn tối đa 100 ký tự để tránh dữ liệu quá dài.
    keyword = request.args.get(
        "q", ""
    ).strip()[:100]

    # Lấy trạng thái mà Admin muốn lọc.
    # Chuyển thành chữ in hoa để thống nhất với MySQL.
    status_filter = request.args.get(
        "status", ""
    ).strip().upper()

    # Chỉ chấp nhận các trạng thái nằm trong danh sách cho phép.
    # Nếu giá trị không hợp lệ thì hiển thị tất cả trạng thái.
    if status_filter not in REQUEST_STATUSES:
        status_filter = ""

    # -------------------------------------------------
    # 2. LẤY SỐ TRANG HIỆN TẠI
    # -------------------------------------------------

    # Đọc số trang từ địa chỉ URL.
    # Ví dụ: /admin/requests?page=2
    try:
        page = int(request.args.get("page", 1))

    except (TypeError, ValueError):
        page = 1

    # Không cho phép số trang nhỏ hơn 1.
    page = max(page, 1)

    # -------------------------------------------------
    # 3. THỐNG KÊ TỔNG SỐ YÊU CẦU
    # -------------------------------------------------

    # Đếm tổng số hồ sơ, số hồ sơ đang chờ,
    # số hồ sơ đã được duyệt và số hồ sơ bị từ chối.
    #
    # COALESCE dùng để trả về 0 nếu kết quả là NULL.
    stats_row = db.session.execute(
        text("""
            SELECT
                COUNT(*) AS total_requests,

                COALESCE(
                    SUM(status = 'PENDING'),
                    0
                ) AS pending_count,

                COALESCE(
                    SUM(status = 'APPROVED'),
                    0
                ) AS approved_count,

                COALESCE(
                    SUM(status = 'REJECTED'),
                    0
                ) AS rejected_count

            FROM lecturer_requests
        """)
    ).mappings().one()

    # Chuyển kết quả truy vấn thành Dictionary
    # để dễ dàng sử dụng trong file HTML.
    stats = dict(stats_row)

    # -------------------------------------------------
    # 4. XÂY DỰNG ĐIỀU KIỆN TÌM KIẾM VÀ LỌC
    # -------------------------------------------------

    # Danh sách chứa các điều kiện WHERE của câu SQL.
    conditions = []

    # Dictionary chứa các giá trị truyền vào câu SQL.
    params = {}

    # Nếu Admin nhập từ khóa tìm kiếm.
    if keyword:

        # Tìm theo họ tên, email hoặc chuyên môn.
        conditions.append("""
            (
                LOWER(u.full_name) LIKE :keyword
                OR LOWER(u.email) LIKE :keyword
                OR LOWER(lr.specialization) LIKE :keyword
            )
        """)

        # Tìm kiếm không phân biệt chữ hoa và chữ thường.
        params["keyword"] = f"%{keyword.lower()}%"

    # Nếu Admin chọn một trạng thái cụ thể.
    if status_filter:

        conditions.append(
            "lr.status = :status"
        )

        params["status"] = status_filter

    # Chỉ tạo WHERE nếu có điều kiện tìm kiếm hoặc lọc.
    where_clause = ""

    if conditions:
        where_clause = "WHERE " + " AND ".join(conditions)

    # -------------------------------------------------
    # 5. ĐẾM SỐ YÊU CẦU SAU KHI TÌM KIẾM VÀ LỌC
    # -------------------------------------------------

    # Truy vấn số hồ sơ phù hợp với điều kiện hiện tại.
    total_filtered = db.session.execute(
        text(f"""
            SELECT COUNT(*)

            FROM lecturer_requests lr

            JOIN users u
                ON u.user_id = lr.user_id

            {where_clause}
        """),
        params,
    ).scalar_one()

    # Tính tổng số trang.
    # Ví dụ: 25 yêu cầu, mỗi trang 10 yêu cầu thì có 3 trang.
    total_pages = max(
        1,
        ceil(total_filtered / PER_PAGE)
    )

    # Nếu Admin truy cập trang vượt quá số trang hiện có,
    # tự động đưa về trang cuối cùng.
    page = min(page, total_pages)

    # Tính vị trí bản ghi bắt đầu của trang hiện tại.
    offset = (page - 1) * PER_PAGE

    # -------------------------------------------------
    # 6. LẤY DANH SÁCH YÊU CẦU TỪ DATABASE
    # -------------------------------------------------

    # Kết hợp bảng lecturer_requests với users
    # để lấy thông tin người gửi yêu cầu.
    #
    # Các hồ sơ PENDING được đưa lên trước
    # để Admin dễ xử lý những yêu cầu mới.
    request_rows = db.session.execute(
        text(f"""
            SELECT
                lr.request_id,
                lr.user_id,
                lr.specialization,
                lr.experience_years,
                lr.status,
                lr.submitted_at,
                lr.reviewed_at,

                u.full_name,
                u.email,
                u.account_status,
                r.role_name

            FROM lecturer_requests lr

            JOIN users u
                ON u.user_id = lr.user_id

            JOIN roles r
                ON r.role_id = u.role_id

            {where_clause}

            ORDER BY
                CASE
                    WHEN lr.status = 'PENDING' THEN 0
                    ELSE 1
                END,

                lr.submitted_at DESC,
                lr.request_id DESC

            LIMIT :limit
            OFFSET :offset
        """),
        {
            **params,
            "limit": PER_PAGE,
            "offset": offset,
        },
    ).mappings().all()

    # Chuyển từng bản ghi thành Dictionary
    # để truyền sang giao diện HTML.
    requests_list = [
        dict(row)
        for row in request_rows
    ]

    # -------------------------------------------------
    # 7. TÍNH THÔNG TIN PHÂN TRANG
    # -------------------------------------------------

    # Xác định số thứ tự bản ghi đầu tiên trên trang.
    # Nếu không có dữ liệu thì trả về 0.
    start_number = (
        offset + 1
        if total_filtered > 0
        else 0
    )

    # Xác định số thứ tự bản ghi cuối cùng trên trang.
    end_number = min(
        offset + PER_PAGE,
        total_filtered
    )

    # -------------------------------------------------
    # 8. GỬI DỮ LIỆU SANG GIAO DIỆN DANH SÁCH
    # -------------------------------------------------

    return render_template(
        "admin/requests.html",

        # Danh sách hồ sơ.
        requests=requests_list,

        # Số liệu thống kê.
        stats=stats,

        # Giá trị tìm kiếm và bộ lọc hiện tại.
        keyword=keyword,
        status_filter=status_filter,

        # Thông tin phân trang.
        page=page,
        total_pages=total_pages,
        total_filtered=total_filtered,

        # Số thứ tự bản ghi đang hiển thị.
        start_number=start_number,
        end_number=end_number,
    )

# =====================================================
# CHỨC NĂNG 2: XEM CHI TIẾT HỒ SƠ XIN TRỞ THÀNH GIẢNG VIÊN
# =====================================================

@admin_bp.get("/requests/<int:request_id>")
@admin_required
def lecturer_request_detail(request_id):
    """
    Hiển thị đầy đủ thông tin của một hồ sơ xin trở thành Giảng viên.

    Thông tin bao gồm:
    - Họ tên và email người gửi.
    - Chuyên môn và số năm kinh nghiệm.
    - Thông tin nghề nghiệp và phần giới thiệu.
    - Trạng thái xét duyệt.
    - Thông tin Admin đã xử lý hồ sơ (nếu có).
    - Danh sách tài liệu minh chứng đính kèm.
    """
    # -------------------------------------------------
    # 1. LẤY THÔNG TIN CHI TIẾT HỒ SƠ
    # -------------------------------------------------

    # Kết hợp lecturer_requests với users
    # để lấy thông tin người gửi hồ sơ.
    #
    # LEFT JOIN users reviewer dùng để lấy tên Admin
    # đã xử lý hồ sơ. Nếu chưa được xử lý thì giá trị này là NULL.
    request_row = db.session.execute(
        text("""
            SELECT
                lr.request_id,
                lr.user_id,
                lr.specialization,
                lr.experience_years,
                lr.professional_info,
                lr.introduction,
                lr.status,
                lr.reviewed_by_user_id,
                lr.reviewed_at,
                lr.review_note,
                lr.submitted_at,
                lr.updated_at,

                u.full_name,
                u.email,
                u.account_status,
                u.role_id,
                r.role_name,

                reviewer.full_name AS reviewer_name

            FROM lecturer_requests lr

            JOIN users u
                ON u.user_id = lr.user_id

            JOIN roles r
                ON r.role_id = u.role_id

            LEFT JOIN users reviewer
                ON reviewer.user_id = lr.reviewed_by_user_id

            WHERE lr.request_id = :request_id

            LIMIT 1
        """),
        {
            "request_id": request_id
        },
    ).mappings().first()

    # Nếu không tìm thấy hồ sơ thì trả về lỗi 404.
    # Điều này giúp tránh mở trang chi tiết không tồn tại.
    if not request_row:
        abort(404)

    # Chuyển thông tin hồ sơ thành Dictionary.
    lecturer_request = dict(request_row)

    # -------------------------------------------------
    # 2. LẤY DANH SÁCH TÀI LIỆU MINH CHỨNG
    # -------------------------------------------------

    # Một hồ sơ có thể có nhiều tài liệu minh chứng.
    # Vì vậy, cần truy vấn riêng bảng lecturer_request_documents.
    document_rows = db.session.execute(
        text("""
            SELECT
                document_id,
                request_id,
                file_name,
                file_url,
                file_type,
                uploaded_at

            FROM lecturer_request_documents

            WHERE request_id = :request_id

            ORDER BY
                uploaded_at DESC,
                document_id DESC
        """),
        {
            "request_id": request_id
        },
    ).mappings().all()

    # Chuyển danh sách tài liệu thành Dictionary.
    documents = [
        dict(row)
        for row in document_rows
    ]

    # -------------------------------------------------
    # 3. GỬI DỮ LIỆU SANG GIAO DIỆN CHI TIẾT HỒ SƠ
    # -------------------------------------------------

    return render_template(
        "admin/lecturer_request_detail.html",

        # Thông tin hồ sơ đang xem.
        lecturer_request=lecturer_request,

        # Danh sách tài liệu minh chứng.
        documents=documents,
    )


# =====================================================
# CHỨC NĂNG 3: DUYỆT VÀ TỪ CHỐI YÊU CẦU LECTURER
# =====================================================

MAX_REVIEW_NOTE_LENGTH = 2000


def _process_lecturer_request_review(request_id, decision):
    """
    Xử lý duyệt hoặc từ chối hồ sơ Lecturer.

    Việc cập nhật role và trạng thái hồ sơ được thực hiện
    trong cùng một transaction.
    """

    return_to_detail = request.form.get("return_to") == "detail"

    review_note = request.form.get(
        "review_note", ""
    ).strip() or None

    # Hàm xác định trang quay lại sau khi xử lý.
    def redirect_after_review():
        if return_to_detail:
            return redirect(
                url_for(
                    "admin.lecturer_request_detail",
                    request_id=request_id
                )
            )

        return redirect(
            url_for("admin.lecturer_requests")
        )

    # Kiểm tra nội dung ghi chú.
    if review_note and len(review_note) > MAX_REVIEW_NOTE_LENGTH:
        flash(
            "Ghi chú xét duyệt không được vượt quá 2000 ký tự.",
            "danger"
        )
        return redirect_after_review()

    # Bắt buộc ghi lý do khi từ chối hồ sơ.
    if decision == "REJECTED" and not review_note:
        flash(
            "Vui lòng nhập lý do từ chối hồ sơ.",
            "warning"
        )
        return redirect_after_review()

    try:
        # -------------------------------------------------
        # 1. KHÓA VÀ KIỂM TRA HỒ SƠ
        # -------------------------------------------------

        request_row = db.session.execute(
            text("""
                SELECT
                    request_id,
                    user_id,
                    status
                FROM lecturer_requests
                WHERE request_id = :request_id
                LIMIT 1
                FOR UPDATE
            """),
            {"request_id": request_id},
        ).mappings().first()

        if not request_row:
            db.session.rollback()
            abort(404)

        # Không cho phép xử lý hồ sơ đã được duyệt hoặc từ chối.
        if request_row["status"] != "PENDING":
            db.session.rollback()

            flash(
                "Hồ sơ này đã được xử lý trước đó. "
                "Không thể thực hiện lại.",
                "warning"
            )

            return redirect_after_review()

        user_id = request_row["user_id"]

        # -------------------------------------------------
        # 2. KHÓA VÀ KIỂM TRA TÀI KHOẢN NGƯỜI GỬI
        # -------------------------------------------------

        user_row = db.session.execute(
            text("""
                SELECT
                    user_id,
                    role_id,
                    account_status
                FROM users
                WHERE user_id = :user_id
                LIMIT 1
                FOR UPDATE
            """),
            {"user_id": user_id},
        ).mappings().first()

        if not user_row:
            db.session.rollback()
            abort(404)

        # Lấy tên role hiện tại.
        current_role = db.session.execute(
            text("""
                SELECT role_name
                FROM roles
                WHERE role_id = :role_id
                LIMIT 1
            """),
            {"role_id": user_row["role_id"]},
        ).scalar_one_or_none()

        # Hồ sơ PENDING phải thuộc tài khoản Learner.
        if current_role != "LEARNER":
            db.session.rollback()

            flash(
                "Vai trò tài khoản hiện tại không phải LEARNER. "
                "Vui lòng kiểm tra lại hồ sơ.",
                "warning"
            )

            return redirect_after_review()

        # -------------------------------------------------
        # 3. XỬ LÝ DUYỆT HOẶC TỪ CHỐI
        # -------------------------------------------------

        if decision == "APPROVED":

            # Không duyệt tài khoản đang khóa hoặc vô hiệu hóa.
            if user_row["account_status"] != "ACTIVE":
                db.session.rollback()

                flash(
                    "Tài khoản đang bị khóa hoặc vô hiệu hóa. "
                    "Vui lòng kiểm tra và kích hoạt tài khoản "
                    "trước khi duyệt.",
                    "warning"
                )

                return redirect_after_review()

            # Lấy role_id của Lecturer theo tên vai trò.
            lecturer_role_id = db.session.execute(
                text("""
                    SELECT role_id
                    FROM roles
                    WHERE role_name = 'LECTURER'
                    LIMIT 1
                """)
            ).scalar_one_or_none()

            if lecturer_role_id is None:
                db.session.rollback()

                flash(
                    "Không tìm thấy vai trò LECTURER trong hệ thống.",
                    "danger"
                )

                return redirect_after_review()

            # Chuyển tài khoản từ LEARNER sang LECTURER.
            db.session.execute(
                text("""
                    UPDATE users
                    SET role_id = :role_id
                    WHERE user_id = :user_id
                """),
                {
                    "role_id": lecturer_role_id,
                    "user_id": user_id,
                },
            )

            success_message = (
                "Đã duyệt yêu cầu thành công. "
                "Tài khoản hiện đã được cấp quyền Giảng viên."
            )

            success_category = "success"

        elif decision == "REJECTED":

            # Từ chối không thay đổi role và trạng thái tài khoản.
            success_message = "Đã từ chối yêu cầu trở thành Giảng viên."

            success_category = "warning"

        else:
            db.session.rollback()
            abort(400)

        # -------------------------------------------------
        # 4. CẬP NHẬT THÔNG TIN XÉT DUYỆT
        # -------------------------------------------------

        update_result = db.session.execute(
            text("""
                UPDATE lecturer_requests
                SET
                    status = :status,
                    reviewed_by_user_id = :reviewer_id,
                    reviewed_at = NOW(),
                    review_note = :review_note
                WHERE request_id = :request_id
                  AND status = 'PENDING'
            """),
            {
                "status": decision,
                "reviewer_id": current_user.user_id,
                "review_note": review_note,
                "request_id": request_id,
            },
        )

        if update_result.rowcount != 1:
            db.session.rollback()

            flash(
                "Không thể cập nhật hồ sơ. "
                "Vui lòng tải lại trang và kiểm tra trạng thái.",
                "warning"
            )

            return redirect_after_review()

        # -------------------------------------------------
        # 5. COMMIT TOÀN BỘ TRANSACTION
        # -------------------------------------------------

        db.session.commit()

        flash(success_message, success_category)

    except SQLAlchemyError:
        db.session.rollback()

        current_app.logger.exception(
            "Không thể xét duyệt hồ sơ Lecturer #%s",
            request_id
        )

        flash(
            "Có lỗi Database khi xử lý hồ sơ. Vui lòng thử lại.",
            "danger"
        )

    return redirect_after_review()


# -----------------------------------------------------
# ROUTE DUYỆT HỒ SƠ
# -----------------------------------------------------

@admin_bp.post("/requests/<int:request_id>/approve")
@admin_required
def approve_lecturer_request(request_id):

    return _process_lecturer_request_review(
        request_id,
        "APPROVED"
    )


# -----------------------------------------------------
# ROUTE TỪ CHỐI HỒ SƠ
# -----------------------------------------------------

@admin_bp.post("/requests/<int:request_id>/reject")
@admin_required
def reject_lecturer_request(request_id):

    return _process_lecturer_request_review(
        request_id,
        "REJECTED"
    )
