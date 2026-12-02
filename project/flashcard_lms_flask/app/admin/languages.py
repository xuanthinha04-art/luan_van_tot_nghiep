
import re
from math import ceil

from flask import abort, flash, redirect, render_template, request, url_for
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError, SQLAlchemyError

from app.extensions import db
from .blueprint import admin_bp
from .common import admin_required


PER_PAGE = 10


# =========================================
# HÀM LẤY VÀ KIỂM TRA DỮ LIỆU NGÔN NGỮ
# =========================================

def get_language(language_id):
    return db.session.execute(
        text("""
            SELECT
                language_id,
                language_name,
                language_code,
                description,
                status,
                created_at,
                updated_at
            FROM languages
            WHERE language_id = :language_id
            LIMIT 1
        """),
        {"language_id": language_id},
    ).mappings().first()


def validate_language_form():
    """Kiểm tra dữ liệu trước khi thêm hoặc cập nhật ngôn ngữ."""
    language_name = " ".join(
        request.form.get("language_name", "").split()
    )
    language_code = request.form.get(
        "language_code", ""
    ).strip().lower()
    description = request.form.get(
        "description", ""
    ).strip()

    if not language_name:
        return None, "Vui lòng nhập tên ngôn ngữ."

    if len(language_name) > 100:
        return None, "Tên ngôn ngữ không được vượt quá 100 ký tự."

    if not re.fullmatch(r"[a-z0-9-]{2,10}", language_code):
        return None, "Mã ngôn ngữ phải có từ 2–10 ký tự, chỉ gồm chữ cái, số hoặc dấu gạch ngang."

    return {
        "language_name": language_name,
        "language_code": language_code,
        "description": description or None,
    }, None


# =========================================
# 1. DANH SÁCH NGÔN NGỮ
# =========================================

@admin_bp.get("/languages")
@admin_required
def languages():
    keyword = request.args.get("q", "").strip()[:100]
    status_filter = request.args.get(
        "status", ""
    ).strip().upper()

    if status_filter not in {"ACTIVE", "INACTIVE"}:
        status_filter = ""

    try:
        page = max(int(request.args.get("page", 1)), 1)
    except (TypeError, ValueError):
        page = 1

    # Thống kê tổng số ngôn ngữ.
    stats_row = db.session.execute(
        text("""
            SELECT
                COUNT(*) AS total_languages,
                COALESCE(SUM(status = 'ACTIVE'), 0) AS active_languages,
                COALESCE(SUM(status = 'INACTIVE'), 0) AS inactive_languages
            FROM languages
        """)
    ).mappings().first()

    stats = dict(stats_row)

    # Xây dựng điều kiện tìm kiếm và lọc.
    conditions = []
    params = {}

    if keyword:
        conditions.append("""
            (
                language_name LIKE :keyword
                OR language_code LIKE :keyword
            )
        """)
        params["keyword"] = f"%{keyword}%"

    if status_filter:
        conditions.append("status = :status")
        params["status"] = status_filter

    where_sql = ""
    if conditions:
        where_sql = "WHERE " + " AND ".join(conditions)

    # Đếm số lượng kết quả phù hợp.
    total_filtered = db.session.execute(
        text(f"""
            SELECT COUNT(*)
            FROM languages
            {where_sql}
        """),
        params,
    ).scalar() or 0

    total_pages = max(ceil(total_filtered / PER_PAGE), 1)
    page = min(page, total_pages)

    offset = (page - 1) * PER_PAGE

    # Lấy danh sách ngôn ngữ theo trang.
    language_rows = db.session.execute(
        text(f"""
            SELECT
                language_id,
                language_name,
                language_code,
                description,
                status,
                created_at,
                updated_at
            FROM languages
            {where_sql}
            ORDER BY created_at DESC, language_id DESC
            LIMIT :limit OFFSET :offset
        """),
        {
            **params,
            "limit": PER_PAGE,
            "offset": offset,
        },
    ).mappings().all()

    languages_list = [
        dict(row) for row in language_rows
    ]

    start_number = (
        offset + 1 if total_filtered > 0 else 0
    )
    end_number = min(
        offset + PER_PAGE,
        total_filtered,
    )

    return render_template(
        "admin/languages.html",
        languages=languages_list,
        stats=stats,
        keyword=keyword,
        status_filter=status_filter,
        page=page,
        total_pages=total_pages,
        total_filtered=total_filtered,
        start_number=start_number,
        end_number=end_number,
    )


# =========================================
# 2. THÊM NGÔN NGỮ
# =========================================

@admin_bp.route(
    "/languages/create",
    methods=["GET", "POST"]
)
@admin_required
def create_language():
    if request.method == "GET":
        return render_template(
            "admin/language_form.html",
            language=None,
            form_title="Thêm ngôn ngữ",
        )

    data, error = validate_language_form()

    if error:
        flash(error, "danger")
        return redirect(url_for("admin.create_language"))

    try:
        # Kiểm tra mã ngôn ngữ đã được sử dụng chưa.
        existing = db.session.execute(
            text("""
                SELECT language_id
                FROM languages
                WHERE language_code = :language_code
                LIMIT 1
            """),
            {"language_code": data["language_code"]},
        ).scalar()

        if existing:
            flash("Mã ngôn ngữ này đã tồn tại.", "danger")
            return redirect(url_for("admin.create_language"))

        db.session.execute(
            text("""
                INSERT INTO languages (
                    language_name,
                    language_code,
                    description,
                    status
                )
                VALUES (
                    :language_name,
                    :language_code,
                    :description,
                    'ACTIVE'
                )
            """),
            data,
        )

        db.session.commit()
        flash("Thêm ngôn ngữ thành công.", "success")
        return redirect(url_for("admin.languages"))

    except IntegrityError:
        db.session.rollback()
        flash("Mã ngôn ngữ đã tồn tại.", "danger")

    except SQLAlchemyError:
        db.session.rollback()
        flash("Không thể thêm ngôn ngữ. Vui lòng thử lại.", "danger")

    return redirect(url_for("admin.create_language"))


# =========================================
# 3. CHỈNH SỬA NGÔN NGỮ
# =========================================

@admin_bp.route(
    "/languages/<int:language_id>/edit",
    methods=["GET", "POST"]
)
@admin_required
def edit_language(language_id):
    language = get_language(language_id)

    if not language:
        abort(404)

    if request.method == "GET":
        return render_template(
            "admin/language_form.html",
            language=dict(language),
            form_title="Chỉnh sửa ngôn ngữ",
        )

    data, error = validate_language_form()

    if error:
        flash(error, "danger")
        return redirect(
            url_for(
                "admin.edit_language",
                language_id=language_id,
            )
        )

    try:
        # Không cho phép trùng mã với ngôn ngữ khác.
        existing = db.session.execute(
            text("""
                SELECT language_id
                FROM languages
                WHERE language_code = :language_code
                  AND language_id <> :language_id
                LIMIT 1
            """),
            {
                "language_code": data["language_code"],
                "language_id": language_id,
            },
        ).scalar()

        if existing:
            flash("Mã ngôn ngữ đã được sử dụng.", "danger")
            return redirect(
                url_for(
                    "admin.edit_language",
                    language_id=language_id,
                )
            )

        db.session.execute(
            text("""
                UPDATE languages
                SET
                    language_name = :language_name,
                    language_code = :language_code,
                    description = :description,
                    updated_at = CURRENT_TIMESTAMP
                WHERE language_id = :language_id
            """),
            {
                **data,
                "language_id": language_id,
            },
        )

        db.session.commit()
        flash("Cập nhật ngôn ngữ thành công.", "success")
        return redirect(url_for("admin.languages"))

    except IntegrityError:
        db.session.rollback()
        flash("Mã ngôn ngữ đã tồn tại.", "danger")

    except SQLAlchemyError:
        db.session.rollback()
        flash("Không thể cập nhật ngôn ngữ.", "danger")

    return redirect(
        url_for(
            "admin.edit_language",
            language_id=language_id,
        )
    )


# =========================================
# 4. KÍCH HOẠT / NGỪNG HOẠT ĐỘNG
# =========================================

@admin_bp.post(
    "/languages/<int:language_id>/toggle-status"
)
@admin_required
def toggle_language_status(language_id):
    try:
        language = get_language(language_id)

        if not language:
            abort(404)

        if language["status"] == "ACTIVE":
            new_status = "INACTIVE"
            message = (
                f"Đã ngừng hoạt động ngôn ngữ "
                f"{language['language_name']}."
            )
            message_category = "danger"

        elif language["status"] == "INACTIVE":
            new_status = "ACTIVE"
            message = (
                f"Đã kích hoạt ngôn ngữ "
                f"{language['language_name']}."
            )
            message_category = "success"
        else:
            flash("Trạng thái ngôn ngữ không hợp lệ.", "warning")
            return redirect(url_for("admin.languages"))

        db.session.execute(
            text("""
                UPDATE languages
                SET
                    status = :status,
                    updated_at = CURRENT_TIMESTAMP
                WHERE language_id = :language_id
            """),
            {
                "status": new_status,
                "language_id": language_id,
            },
        )

        db.session.commit()
        flash(message, message_category)

    except SQLAlchemyError:
        db.session.rollback()
        flash("Không thể thay đổi trạng thái ngôn ngữ.", "danger")

    return redirect(url_for("admin.languages"))
