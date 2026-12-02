
import re
from math import ceil

from flask import abort, current_app, flash, redirect, render_template, request, url_for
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


# =========================================
# 5. TỔNG QUAN NGÔN NGỮ
# =========================================

@admin_bp.get("/languages/<int:language_id>")
@admin_required
def language_detail(language_id):
    # Lấy thông tin ngôn ngữ.
    language_row = get_language(language_id)

    if not language_row:
        abort(404)

    language = dict(language_row)
    params = {"language_id": language_id}

    try:
        # Thống kê chủ đề.
        topic_stats = db.session.execute(
            text("""
                SELECT
                    COUNT(*) AS total_topics,
                    COALESCE(SUM(status = 'ACTIVE'), 0) AS active_topics,
                    COALESCE(SUM(status = 'INACTIVE'), 0) AS inactive_topics
                FROM topics
                WHERE language_id = :language_id
            """),
            params,
        ).mappings().first()

        # Thống kê khóa học.
        course_stats = db.session.execute(
            text("""
                SELECT
                    COUNT(*) AS total_courses,
                    COALESCE(SUM(status = 'PUBLISHED'), 0) AS published_courses,
                    COALESCE(SUM(status = 'DRAFT'), 0) AS draft_courses,
                    COALESCE(SUM(status = 'UNPUBLISHED'), 0) AS unpublished_courses
                FROM courses
                WHERE language_id = :language_id
            """),
            params,
        ).mappings().first()

        # Thống kê bài học.
        lesson_stats = db.session.execute(
            text("""
                SELECT
                    COUNT(l.lesson_id) AS total_lessons,
                    COALESCE(SUM(l.status = 'PUBLISHED'), 0) AS published_lessons
                FROM lessons l
                JOIN courses c ON c.course_id = l.course_id
                WHERE c.language_id = :language_id
            """),
            params,
        ).mappings().first()

        # Thống kê người học đã được duyệt, không đếm trùng giữa các khóa học.
        learner_stats = db.session.execute(
            text("""
                SELECT
                    COUNT(DISTINCT e.learner_user_id) AS total_learners
                FROM enrollments e
                JOIN courses c ON c.course_id = e.course_id
                WHERE c.language_id = :language_id
                  AND e.status = 'APPROVED'
            """),
            params,
        ).mappings().first()

        # Chỉ thống kê bộ từ chung do Admin quản lý.
        common_stats = db.session.execute(
            text("""
                SELECT
                    COUNT(DISTINCT vs.set_id) AS total_sets,
                    COUNT(vi.item_id) AS total_items,
                    COALESCE(SUM(vi.status = 'ACTIVE'), 0) AS active_items
                FROM vocabulary_sets vs
                LEFT JOIN vocabulary_items vi ON vi.set_id = vs.set_id
                WHERE vs.language_id = :language_id
                  AND vs.set_type = 'COMMON'
                  AND vs.owner_user_id IS NULL
            """),
            params,
        ).mappings().first()

        # Danh sách chủ đề và thống kê nội dung của từng chủ đề.
        topic_rows = db.session.execute(
            text("""
                SELECT
                    t.topic_id,
                    t.topic_name,
                    t.description,
                    t.level,
                    t.status,
                    (
                        SELECT COUNT(*)
                        FROM courses c
                        WHERE c.topic_id = t.topic_id
                          AND c.language_id = t.language_id
                    ) AS total_courses,
                    (
                        SELECT COUNT(l.lesson_id)
                        FROM courses c
                        JOIN lessons l ON l.course_id = c.course_id
                        WHERE c.topic_id = t.topic_id
                          AND c.language_id = t.language_id
                    ) AS total_lessons,
                    (
                        SELECT COUNT(*)
                        FROM vocabulary_sets vs
                        WHERE vs.topic_id = t.topic_id
                          AND vs.language_id = t.language_id
                          AND vs.set_type = 'COMMON'
                          AND vs.owner_user_id IS NULL
                    ) AS common_sets
                FROM topics t
                WHERE t.language_id = :language_id
                ORDER BY t.topic_name
            """),
            params,
        ).mappings().all()

        # Danh sách khóa học đã xuất bản theo ngôn ngữ.
        # JOIN topics bằng cả language_id và topic_id vì đây là khóa ngoại kép.
        course_rows = db.session.execute(
            text("""
                SELECT
                    c.course_id,
                    c.course_name,
                    c.description,
                    c.status,
                    c.created_at,
                    u.full_name AS creator_name,
                    u.email AS creator_email,
                    t.topic_name,
                    (
                        SELECT COUNT(*)
                        FROM lessons l
                        WHERE l.course_id = c.course_id
                    ) AS total_lessons,
                    (
                        SELECT COUNT(DISTINCT e.learner_user_id)
                        FROM enrollments e
                        WHERE e.course_id = c.course_id
                          AND e.status = 'APPROVED'
                    ) AS approved_learners
                FROM courses c
                JOIN users u
                    ON u.user_id = c.created_by_user_id
                LEFT JOIN topics t
                    ON t.language_id = c.language_id
                   AND t.topic_id = c.topic_id
                WHERE c.language_id = :language_id
                  AND c.status = 'PUBLISHED'
                ORDER BY c.created_at DESC, c.course_id DESC
            """),
            params,
        ).mappings().all()

        # Tập hợp Giảng viên tạo khóa học hoặc được phân công.
        # UNION giúp loại trùng một Giảng viên trong cùng một khóa học.
        lecturer_rows = db.session.execute(
            text("""
                SELECT
                    u.user_id,
                    u.full_name,
                    u.email,
                    u.avatar_url,
                    u.account_status,
                    COUNT(DISTINCT related.course_id) AS total_courses,
                    COUNT(DISTINCT CASE
                        WHEN e.status = 'APPROVED'
                        THEN e.learner_user_id
                    END) AS total_learners
                FROM (
                    SELECT
                        c.created_by_user_id AS lecturer_user_id,
                        c.course_id
                    FROM courses c
                    WHERE c.language_id = :language_id

                    UNION

                    SELECT
                        cl.lecturer_user_id,
                        cl.course_id
                    FROM course_lecturers cl
                    JOIN courses c ON c.course_id = cl.course_id
                    WHERE c.language_id = :language_id
                ) AS related
                JOIN users u ON u.user_id = related.lecturer_user_id
                JOIN roles r ON r.role_id = u.role_id
                LEFT JOIN enrollments e ON e.course_id = related.course_id
                WHERE r.role_name = 'LECTURER'
                GROUP BY
                    u.user_id,
                    u.full_name,
                    u.email,
                    u.avatar_url,
                    u.account_status
                ORDER BY u.full_name
            """),
            params,
        ).mappings().all()

        # Danh sách bộ từ COMMON của ngôn ngữ.
        common_set_rows = db.session.execute(
            text("""
                SELECT
                    vs.set_id,
                    vs.set_name,
                    vs.description,
                    vs.topic_id,
                    vs.status,
                    t.topic_name,
                    (
                        SELECT COUNT(*)
                        FROM vocabulary_items vi
                        WHERE vi.set_id = vs.set_id
                    ) AS total_items,
                    (
                        SELECT COUNT(*)
                        FROM vocabulary_items vi
                        WHERE vi.set_id = vs.set_id
                          AND vi.status = 'ACTIVE'
                    ) AS active_items
                FROM vocabulary_sets vs
                LEFT JOIN topics t
                    ON t.topic_id = vs.topic_id
                   AND t.language_id = vs.language_id
                WHERE vs.language_id = :language_id
                  AND vs.set_type = 'COMMON'
                  AND vs.owner_user_id IS NULL
                ORDER BY vs.created_at DESC, vs.set_id DESC
            """),
            params,
        ).mappings().all()

    except SQLAlchemyError:
        db.session.rollback()
        current_app.logger.exception(
            "Lỗi khi tải tổng quan ngôn ngữ %s", language_id
        )
        flash("Không thể tải thông tin ngôn ngữ.", "danger")
        return redirect(url_for("admin.languages"))

    return render_template(
        "admin/language_detail.html",
        language=language,
        topic_stats=dict(topic_stats),
        course_stats=dict(course_stats),
        lesson_stats=dict(lesson_stats),
        learner_stats=dict(learner_stats),
        common_stats=dict(common_stats),
        topics=[dict(row) for row in topic_rows],
        courses=[dict(row) for row in course_rows],
        lecturers=[dict(row) for row in lecturer_rows],
        common_sets=[dict(row) for row in common_set_rows],
    )


# =========================================
# 6. CHI TIẾT GIẢNG VIÊN THEO NGÔN NGỮ
# =========================================

@admin_bp.get(
    "/languages/<int:language_id>/lecturers/<int:user_id>"
)
@admin_required
def language_lecturer_detail(language_id, user_id):
    # Kiểm tra ngôn ngữ.
    language_row = get_language(language_id)

    if not language_row:
        abort(404)

    language = dict(language_row)
    params = {
        "language_id": language_id,
        "user_id": user_id,
    }

    try:
        # Chỉ cho xem tài khoản có vai trò LECTURER
        # và có liên quan đến khóa học của ngôn ngữ này.
        lecturer_row = db.session.execute(
            text("""
                SELECT
                    u.user_id,
                    u.full_name,
                    u.email,
                    u.avatar_url,
                    u.account_status,
                    u.registered_at
                FROM users u
                JOIN roles r ON r.role_id = u.role_id
                WHERE u.user_id = :user_id
                  AND r.role_name = 'LECTURER'
                  AND (
                      EXISTS (
                          SELECT 1
                          FROM courses c
                          WHERE c.language_id = :language_id
                            AND c.created_by_user_id = u.user_id
                      )
                      OR EXISTS (
                          SELECT 1
                          FROM course_lecturers cl
                          JOIN courses c ON c.course_id = cl.course_id
                          WHERE c.language_id = :language_id
                            AND cl.lecturer_user_id = u.user_id
                      )
                  )
                LIMIT 1
            """),
            params,
        ).mappings().first()

        if not lecturer_row:
            abort(404)

        lecturer = dict(lecturer_row)

        # Thống kê các khóa học Giảng viên tạo hoặc được phân công.
        lecturer_stats = db.session.execute(
            text("""
                SELECT
                    COUNT(DISTINCT c.course_id) AS total_courses,
                    COUNT(DISTINCT l.lesson_id) AS total_lessons,
                    COUNT(DISTINCT CASE
                        WHEN c.status = 'PUBLISHED'
                        THEN c.course_id
                    END) AS published_courses,
                    COUNT(DISTINCT CASE
                        WHEN e.status = 'APPROVED'
                        THEN e.learner_user_id
                    END) AS total_learners
                FROM courses c
                LEFT JOIN course_lecturers cl
                    ON cl.course_id = c.course_id
                   AND cl.lecturer_user_id = :user_id
                LEFT JOIN lessons l ON l.course_id = c.course_id
                LEFT JOIN enrollments e ON e.course_id = c.course_id
                WHERE c.language_id = :language_id
                  AND (
                      c.created_by_user_id = :user_id
                      OR cl.lecturer_user_id = :user_id
                  )
            """),
            params,
        ).mappings().first()

        # Danh sách khóa học liên quan đến Giảng viên.
        course_rows = db.session.execute(
            text("""
                SELECT
                    c.course_id,
                    c.course_name,
                    c.description,
                    c.status,
                    c.created_at,
                    CASE
                        WHEN c.created_by_user_id = :user_id
                        THEN 'Người tạo'
                        ELSE 'Được phân công'
                    END AS participation_type,
                    (
                        SELECT COUNT(*)
                        FROM lessons l
                        WHERE l.course_id = c.course_id
                    ) AS total_lessons,
                    (
                        SELECT COUNT(DISTINCT e.learner_user_id)
                        FROM enrollments e
                        WHERE e.course_id = c.course_id
                          AND e.status = 'APPROVED'
                    ) AS approved_learners
                FROM courses c
                LEFT JOIN course_lecturers cl
                    ON cl.course_id = c.course_id
                   AND cl.lecturer_user_id = :user_id
                WHERE c.language_id = :language_id
                  AND (
                      c.created_by_user_id = :user_id
                      OR cl.lecturer_user_id = :user_id
                  )
                ORDER BY c.created_at DESC, c.course_id DESC
            """),
            params,
        ).mappings().all()

        # Các bộ từ thuộc nguồn LECTURER do tài khoản này tạo/sở hữu.
        lecturer_set_rows = db.session.execute(
            text("""
                SELECT
                    vs.set_id,
                    vs.set_name,
                    vs.description,
                    vs.status,
                    vs.topic_id,
                    vs.created_at,
                    t.topic_name,
                    (
                        SELECT COUNT(*)
                        FROM vocabulary_items vi
                        WHERE vi.set_id = vs.set_id
                    ) AS total_items,
                    (
                        SELECT COUNT(*)
                        FROM vocabulary_items vi
                        WHERE vi.set_id = vs.set_id
                          AND vi.status = 'ACTIVE'
                    ) AS active_items
                FROM vocabulary_sets vs
                LEFT JOIN topics t
                    ON t.topic_id = vs.topic_id
                   AND t.language_id = vs.language_id
                WHERE vs.language_id = :language_id
                  AND vs.set_type = 'LECTURER'
                  AND (
                      vs.owner_user_id = :user_id
                      OR vs.created_by_user_id = :user_id
                  )
                ORDER BY vs.created_at DESC, vs.set_id DESC
            """),
            params,
        ).mappings().all()

    except SQLAlchemyError:
        db.session.rollback()
        current_app.logger.exception(
            "Lỗi khi tải Giảng viên %s trong ngôn ngữ %s",
            user_id,
            language_id,
        )
        flash("Không thể tải thông tin Giảng viên.", "danger")
        return redirect(
            url_for("admin.language_detail", language_id=language_id)
        )

    return render_template(
        "admin/language_lecturer_detail.html",
        language=language,
        lecturer=lecturer,
        stats=dict(lecturer_stats),
        courses=[dict(row) for row in course_rows],
        lecturer_sets=[dict(row) for row in lecturer_set_rows],
    )

