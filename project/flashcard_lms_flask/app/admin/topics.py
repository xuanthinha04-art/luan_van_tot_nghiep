
from math import ceil

from flask import abort, flash, redirect, render_template, request, url_for
from flask_login import current_user
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError, SQLAlchemyError

from app.extensions import db
from .blueprint import admin_bp
from .common import admin_required


PER_PAGE = 10
VALID_LEVELS = {"BEGINNER", "INTERMEDIATE", "ADVANCED"}


# =========================================
# HÀM DÙNG CHUNG
# =========================================

def get_topic(topic_id):
    """Lấy thông tin chủ đề và ngôn ngữ tương ứng."""
    return db.session.execute(
        text("""
            SELECT
                t.topic_id,
                t.topic_name,
                t.description,
                t.language_id,
                t.level,
                t.status,
                t.created_by_user_id,
                t.created_at,
                t.updated_at,
                l.language_name,
                l.status AS language_status
            FROM topics t
            JOIN languages l ON l.language_id = t.language_id
            WHERE t.topic_id = :topic_id
            LIMIT 1
        """),
        {"topic_id": topic_id},
    ).mappings().first()


def get_languages(active_only=False):
    """Lấy danh sách ngôn ngữ để hiển thị trong biểu mẫu."""
    condition = "WHERE status = 'ACTIVE'" if active_only else ""

    rows = db.session.execute(
        text(f"""
            SELECT language_id, language_name, language_code, status
            FROM languages
            {condition}
            ORDER BY language_name
        """)
    ).mappings().all()

    return [dict(row) for row in rows]


def validate_topic_form():
    """Kiểm tra tên, mô tả và cấp độ chủ đề."""
    topic_name = " ".join(
        request.form.get("topic_name", "").split()
    )
    description = request.form.get(
        "description", ""
    ).strip()
    level = request.form.get("level", "").strip().upper()

    if not topic_name:
        return None, "Vui lòng nhập tên chủ đề."

    if len(topic_name) > 150:
        return None, "Tên chủ đề không được vượt quá 150 ký tự."

    if level and level not in VALID_LEVELS:
        return None, "Cấp độ chủ đề không hợp lệ."

    return {
        "topic_name": topic_name,
        "description": description or None,
        "level": level or None,
    }, None


def topic_name_exists(language_id, topic_name, exclude_topic_id=None):
    """Kiểm tra tên chủ đề có bị trùng trong cùng ngôn ngữ không."""
    sql = """
        SELECT topic_id
        FROM topics
        WHERE language_id = :language_id
          AND LOWER(topic_name) = LOWER(:topic_name)
    """
    params = {
        "language_id": language_id,
        "topic_name": topic_name,
    }

    if exclude_topic_id is not None:
        sql += " AND topic_id <> :topic_id"
        params["topic_id"] = exclude_topic_id

    sql += " LIMIT 1"

    return db.session.execute(
        text(sql), params
    ).scalar() is not None


# =========================================
# 1. DANH SÁCH CHỦ ĐỀ
# =========================================

@admin_bp.get("/topics")
@admin_required
def topics():
    keyword = request.args.get("q", "").strip()[:100]
    status_filter = request.args.get(
        "status", ""
    ).strip().upper()
    language_raw = request.args.get(
        "language_id", ""
    ).strip()

    if status_filter not in {"ACTIVE", "INACTIVE"}:
        status_filter = ""

    try:
        language_filter = (
            int(language_raw) if language_raw else None
        )
        if language_filter is not None and language_filter <= 0:
            language_filter = None
    except (TypeError, ValueError):
        language_filter = None

    try:
        page = max(int(request.args.get("page", 1)), 1)
    except (TypeError, ValueError):
        page = 1

    # Thống kê tổng số chủ đề.
    stats_row = db.session.execute(
        text("""
            SELECT
                COUNT(*) AS total_topics,
                COALESCE(SUM(status = 'ACTIVE'), 0) AS active_topics,
                COALESCE(SUM(status = 'INACTIVE'), 0) AS inactive_topics
            FROM topics
        """)
    ).mappings().first()

    stats = dict(stats_row)

    # Xây dựng điều kiện tìm kiếm và lọc.
    conditions = []
    params = {}

    if keyword:
        conditions.append("""
            (
                t.topic_name LIKE :keyword
                OR t.description LIKE :keyword
                OR l.language_name LIKE :keyword
                OR l.language_code LIKE :keyword
            )
        """)
        params["keyword"] = f"%{keyword}%"

    if status_filter:
        conditions.append("t.status = :status")
        params["status"] = status_filter

    if language_filter is not None:
        conditions.append("t.language_id = :language_id")
        params["language_id"] = language_filter

    where_sql = ""
    if conditions:
        where_sql = "WHERE " + " AND ".join(conditions)

    # Đếm kết quả sau khi áp dụng bộ lọc.
    total_filtered = db.session.execute(
        text(f"""
            SELECT COUNT(*)
            FROM topics t
            JOIN languages l ON l.language_id = t.language_id
            {where_sql}
        """),
        params,
    ).scalar() or 0

    total_pages = max(ceil(total_filtered / PER_PAGE), 1)
    page = min(page, total_pages)
    offset = (page - 1) * PER_PAGE

    # Lấy danh sách chủ đề.
    topic_rows = db.session.execute(
        text(f"""
            SELECT
                t.topic_id,
                t.topic_name,
                t.description,
                t.language_id,
                t.level,
                t.status,
                t.created_at,
                l.language_name,
                l.language_code,
                l.status AS language_status
            FROM topics t
            JOIN languages l ON l.language_id = t.language_id
            {where_sql}
            ORDER BY t.created_at DESC, t.topic_id DESC
            LIMIT :limit OFFSET :offset
        """),
        {
            **params,
            "limit": PER_PAGE,
            "offset": offset,
        },
    ).mappings().all()

    topics_list = [dict(row) for row in topic_rows]

    start_number = offset + 1 if total_filtered > 0 else 0
    end_number = min(offset + PER_PAGE, total_filtered)

    return render_template(
        "admin/topics.html",
        topics=topics_list,
        languages=get_languages(),
        stats=stats,
        keyword=keyword,
        status_filter=status_filter,
        language_filter=language_filter,
        page=page,
        total_pages=total_pages,
        total_filtered=total_filtered,
        start_number=start_number,
        end_number=end_number,
    )


# =========================================
# 2. THÊM CHỦ ĐỀ
# =========================================

@admin_bp.route(
    "/topics/create",
    methods=["GET", "POST"]
)
@admin_required
def create_topic():
    active_languages = get_languages(active_only=True)

    if request.method == "GET":
        return render_template(
            "admin/topic_form.html",
            topic=None,
            languages=active_languages,
            form_title="Thêm chủ đề",
        )

    data, error = validate_topic_form()

    if error:
        flash(error, "danger")
        return redirect(url_for("admin.create_topic"))

    # Kiểm tra ngôn ngữ được chọn.
    try:
        language_id = int(
            request.form.get("language_id", "")
        )
        if language_id <= 0:
            raise ValueError
    except (TypeError, ValueError):
        flash("Vui lòng chọn ngôn ngữ hợp lệ.", "danger")
        return redirect(url_for("admin.create_topic"))

    try:
        language = db.session.execute(
            text("""
                SELECT language_id, status
                FROM languages
                WHERE language_id = :language_id
                LIMIT 1
            """),
            {"language_id": language_id},
        ).mappings().first()

        if not language or language["status"] != "ACTIVE":
            flash("Ngôn ngữ không tồn tại hoặc đã ngừng hoạt động.", "danger")
            return redirect(url_for("admin.create_topic"))

        if topic_name_exists(language_id, data["topic_name"]):
            flash("Tên chủ đề đã tồn tại trong ngôn ngữ này.", "danger")
            return redirect(url_for("admin.create_topic"))

        db.session.execute(
            text("""
                INSERT INTO topics (
                    topic_name,
                    description,
                    language_id,
                    level,
                    status,
                    created_by_user_id
                )
                VALUES (
                    :topic_name,
                    :description,
                    :language_id,
                    :level,
                    'ACTIVE',
                    :created_by_user_id
                )
            """),
            {
                **data,
                "language_id": language_id,
                "created_by_user_id": current_user.user_id,
            },
        )

        db.session.commit()
        flash("Thêm chủ đề thành công.", "success")
        return redirect(url_for("admin.topics"))

    except IntegrityError:
        db.session.rollback()
        flash("Dữ liệu chủ đề bị trùng hoặc không hợp lệ.", "danger")

    except SQLAlchemyError:
        db.session.rollback()
        flash("Không thể thêm chủ đề. Vui lòng thử lại.", "danger")

    return redirect(url_for("admin.create_topic"))


# =========================================
# 3. CHỈNH SỬA CHỦ ĐỀ
# =========================================

@admin_bp.route(
    "/topics/<int:topic_id>/edit",
    methods=["GET", "POST"]
)
@admin_required
def edit_topic(topic_id):
    topic = get_topic(topic_id)

    if not topic:
        abort(404)

    if request.method == "GET":
        return render_template(
            "admin/topic_form.html",
            topic=dict(topic),
            languages=[],
            form_title="Chỉnh sửa chủ đề",
        )

    data, error = validate_topic_form()

    if error:
        flash(error, "danger")
        return redirect(
            url_for("admin.edit_topic", topic_id=topic_id)
        )

    try:
        # Giữ nguyên language_id để không thay đổi quan hệ hiện tại.
        language_id = topic["language_id"]

        if topic_name_exists(
            language_id,
            data["topic_name"],
            exclude_topic_id=topic_id,
        ):
            flash("Tên chủ đề đã tồn tại trong ngôn ngữ này.", "danger")
            return redirect(
                url_for("admin.edit_topic", topic_id=topic_id)
            )

        db.session.execute(
            text("""
                UPDATE topics
                SET
                    topic_name = :topic_name,
                    description = :description,
                    level = :level,
                    updated_at = CURRENT_TIMESTAMP
                WHERE topic_id = :topic_id
            """),
            {
                **data,
                "topic_id": topic_id,
            },
        )

        db.session.commit()
        flash("Cập nhật chủ đề thành công.", "success")
        return redirect(url_for("admin.topics"))

    except IntegrityError:
        db.session.rollback()
        flash("Dữ liệu chủ đề bị trùng hoặc không hợp lệ.", "danger")

    except SQLAlchemyError:
        db.session.rollback()
        flash("Không thể cập nhật chủ đề.", "danger")

    return redirect(
        url_for("admin.edit_topic", topic_id=topic_id)
    )


# =========================================
# 4. KÍCH HOẠT / NGỪNG HOẠT ĐỘNG
# =========================================

@admin_bp.post(
    "/topics/<int:topic_id>/toggle-status"
)
@admin_required
def toggle_topic_status(topic_id):
    try:
        topic = get_topic(topic_id)

        if not topic:
            abort(404)

        if topic["status"] == "ACTIVE":
            new_status = "INACTIVE"
            message = (
                f"Đã ngừng hoạt động chủ đề "
                f"{topic['topic_name']}."
            )
            category = "danger"

        elif topic["status"] == "INACTIVE":
            new_status = "ACTIVE"
            message = (
                f"Đã kích hoạt chủ đề "
                f"{topic['topic_name']}."
            )
            category = "success"

        else:
            flash("Trạng thái chủ đề không hợp lệ.", "warning")
            return redirect(url_for("admin.topics"))

        db.session.execute(
            text("""
                UPDATE topics
                SET
                    status = :status,
                    updated_at = CURRENT_TIMESTAMP
                WHERE topic_id = :topic_id
            """),
            {
                "status": new_status,
                "topic_id": topic_id,
            },
        )

        db.session.commit()
        flash(message, category)

    except SQLAlchemyError:
        db.session.rollback()
        flash("Không thể thay đổi trạng thái chủ đề.", "danger")

    return redirect(url_for("admin.topics"))
