# Quản lý bài học và gắn bộ Flashcard
from flask import (
    abort,
    flash,
    redirect,
    render_template,
    request,
    url_for,
)

from flask_login import current_user

from sqlalchemy import text

from app.extensions import db

from .blueprint import lecturer_bp
from .common import (
    lecturer_required,
    get_course,
    get_course_publication_stats,
    is_valid_course_lesson,
)
@lecturer_bp.get("/courses/<int:course_id>/lessons")
@lecturer_required
def course_lessons(course_id):

# ========================================
# 1. KIỂM TRA KHÓA HỌC
# ========================================
    course = get_course(course_id)
    # Kiểm tra quyền chỉnh sửa khóa học
    can_edit_course = (
        course["created_by_user_id"] == current_user.user_id
    )

    if not can_edit_course:
        permission = db.session.execute(
            text("""
                SELECT permission
                FROM course_lecturers
                WHERE course_id = :course_id
                AND lecturer_user_id = :user_id
                LIMIT 1
            """),
            {
                "course_id": course_id,
                "user_id": current_user.user_id
            }
        ).scalar()

        can_edit_course = permission == "EDIT"

    params = {
        "course_id": course_id
    }

# ========================================
# 2. LẤY DANH SÁCH BÀI HỌC
# ========================================
    lessons_rows = db.session.execute(
        text(
            """
            SELECT
                le.lesson_id,
                le.course_id,
                le.lesson_name,
                le.description,
                le.theory_content,
                le.lesson_order,
                le.status,

                (
                    SELECT COUNT(DISTINCT lvs.lesson_vocabulary_set_id)
                    FROM lesson_vocabulary_sets lvs
                    WHERE lvs.lesson_id = le.lesson_id
                ) AS flashcard_sets_count,

                (
                    SELECT COUNT(DISTINCT vi.item_id)
                    FROM lesson_vocabulary_sets lvs
                    JOIN vocabulary_sets vs
                        ON vs.set_id = lvs.set_id
                    JOIN vocabulary_items vi
                        ON vi.set_id = vs.set_id
                    WHERE lvs.lesson_id = le.lesson_id
                      AND vs.set_type = 'LECTURER'
                      AND vs.status = 'ACTIVE'
                      AND vs.language_id = (
                          SELECT c.language_id
                          FROM courses c
                          WHERE c.course_id = le.course_id
                      )
                      AND vi.status = 'ACTIVE'
                      AND TRIM(vi.term) <> ''
                      AND TRIM(vi.meaning) <> ''
                ) AS vocabulary_count

            FROM lessons le

            WHERE le.course_id = :course_id

            ORDER BY le.lesson_order ASC, le.lesson_id ASC
            """
        ),
        params
    ).mappings().all()

    lessons = [
        dict(row)
        for row in lessons_rows
    ]

# ========================================
# 3. LẤY CÁC BỘ FLASHCARD ĐÃ GẮN
# ========================================
    attached_rows = db.session.execute(
        text(
            """
            SELECT
                lvs.lesson_id,
                lvs.set_id,
                lvs.display_order,

                vs.set_name,
                vs.set_type,
                vs.status AS set_status,

                (
                    SELECT COUNT(*)
                    FROM vocabulary_items vi
                    WHERE vi.set_id = vs.set_id
                      AND vi.status = 'ACTIVE'
                      AND TRIM(vi.term) <> ''
                      AND TRIM(vi.meaning) <> ''
                ) AS vocabulary_count

            FROM lesson_vocabulary_sets lvs

            JOIN lessons le
                ON le.lesson_id = lvs.lesson_id

            JOIN vocabulary_sets vs
                ON vs.set_id = lvs.set_id

            WHERE le.course_id = :course_id

            ORDER BY
                lvs.lesson_id,
                lvs.display_order,
                vs.set_name
            """
        ),
        params
    ).mappings().all()

    # Gom các bộ Flashcard theo từng bài học
    attached_sets_by_lesson = {}

    for row in attached_rows:

        lesson_id = row["lesson_id"]

        if lesson_id not in attached_sets_by_lesson:
            attached_sets_by_lesson[lesson_id] = []

        attached_sets_by_lesson[lesson_id].append(
            dict(row)
        )

    # Gắn danh sách Flashcard vào từng bài học
    for lesson in lessons:

        lesson["vocabulary_sets"] = (
            attached_sets_by_lesson.get(
                lesson["lesson_id"],
                []
            )
        )

# ========================================
# 4. THỐNG KÊ TỔNG QUAN KHÓA HỌC
# ========================================
    summary_row = db.session.execute(
        text(
            """
            SELECT

                COUNT(DISTINCT le.lesson_id)
                    AS total_lessons,

                COUNT(DISTINCT lvs.lesson_vocabulary_set_id)
                    AS total_flashcard_sets,

                COUNT(
                    DISTINCT CASE
                        WHEN vs.set_type = 'LECTURER'
                         AND vs.status = 'ACTIVE'
                         AND vs.language_id = (
                             SELECT c.language_id
                             FROM courses c
                             WHERE c.course_id = le.course_id
                         )
                         AND vi.status = 'ACTIVE'
                         AND TRIM(vi.term) <> ''
                         AND TRIM(vi.meaning) <> ''
                        THEN vi.item_id
                    END
                ) AS total_vocabulary

            FROM lessons le

            LEFT JOIN lesson_vocabulary_sets lvs
                ON lvs.lesson_id = le.lesson_id

            LEFT JOIN vocabulary_sets vs
                ON vs.set_id = lvs.set_id

            LEFT JOIN vocabulary_items vi
                ON vi.set_id = vs.set_id

            WHERE le.course_id = :course_id
            """
        ),
        params
    ).mappings().first()

    summary = dict(summary_row or {})
    publication_stats = get_course_publication_stats(
        course_id,
        course["language_id"],
    )
    summary.update(publication_stats)

# ========================================
# 5. LẤY CÁC BỘ FLASHCARD CÓ THỂ GẮN
# ========================================
    available_sets_rows = db.session.execute(
        text(
            """
            SELECT
                set_id,
                set_name,
                set_type

            FROM vocabulary_sets

            WHERE language_id = :language_id
              AND set_type = 'LECTURER'
              AND status = 'ACTIVE'
              AND (
                    owner_user_id = :user_id
                    OR created_by_user_id = :user_id
              )

            ORDER BY set_name
            """
        ),
        {
            "language_id": course["language_id"],
            "user_id": current_user.user_id
        }
    ).mappings().all()

    vocabulary_sets = [
        dict(row)
        for row in available_sets_rows
    ]

# ========================================
# 6. TRẢ DỮ LIỆU VỀ GIAO DIỆN
# ========================================
    return render_template(
    "lecturer/lessons.html",
    course=course,
    lessons=lessons,
    summary=summary,
    vocabulary_sets=vocabulary_sets,
    can_edit_course=can_edit_course
)





# ========================================
# CHI TIẾT BÀI HỌC
# ========================================
@lecturer_bp.get("/lessons/<int:lesson_id>")
@lecturer_required
def view_lesson(lesson_id):
    """Hiển thị nội dung một bài học và các bộ Flashcard đang liên kết."""

    lesson_row = db.session.execute(
        text("""
            SELECT
                lesson_id,
                course_id,
                lesson_name,
                description,
                theory_content,
                lesson_order,
                status
            FROM lessons
            WHERE lesson_id = :lesson_id
            LIMIT 1
        """),
        {"lesson_id": lesson_id},
    ).mappings().first()

    if not lesson_row:
        abort(404)

    lesson = dict(lesson_row)
    course = get_course(lesson["course_id"])

    # Kiểm tra quyền sửa: chủ khóa học hoặc giảng viên được cấp quyền EDIT.
    can_edit_course = course["created_by_user_id"] == current_user.user_id
    if not can_edit_course:
        permission = db.session.execute(
            text("""
                SELECT permission
                FROM course_lecturers
                WHERE course_id = :course_id
                  AND lecturer_user_id = :user_id
                LIMIT 1
            """),
            {
                "course_id": lesson["course_id"],
                "user_id": current_user.user_id,
            },
        ).scalar()
        can_edit_course = permission == "EDIT"

    course_info = db.session.execute(
        text("""
            SELECT
                c.course_id,
                c.course_name,
                c.language_id,
                c.topic_id,
                c.status AS course_status,
                l.language_name,
                t.topic_name
            FROM courses c
            JOIN languages l ON l.language_id = c.language_id
            LEFT JOIN topics t
                ON t.topic_id = c.topic_id
               AND t.language_id = c.language_id
            WHERE c.course_id = :course_id
            LIMIT 1
        """),
        {"course_id": lesson["course_id"]},
    ).mappings().first()

    if not course_info:
        abort(404)

    # Chỉ lấy các bộ thực sự được liên kết với bài học này.
    set_rows = db.session.execute(
        text("""
            SELECT
                vs.set_id,
                vs.set_name,
                vs.description,
                vs.set_type,
                vs.status AS set_status,
                vs.language_id,
                vs.topic_id,
                l.language_name,
                t.topic_name,
                lvs.display_order,
                (
                    SELECT COUNT(*)
                    FROM vocabulary_items vi
                    WHERE vi.set_id = vs.set_id
                      AND vi.status = 'ACTIVE'
                      AND TRIM(vi.term) <> ''
                      AND TRIM(vi.meaning) <> ''
                ) AS vocabulary_count
            FROM lesson_vocabulary_sets lvs
            JOIN vocabulary_sets vs ON vs.set_id = lvs.set_id
            JOIN languages l ON l.language_id = vs.language_id
            LEFT JOIN topics t
                ON t.topic_id = vs.topic_id
               AND t.language_id = vs.language_id
            WHERE lvs.lesson_id = :lesson_id
            ORDER BY lvs.display_order ASC, vs.set_name ASC
        """),
        {"lesson_id": lesson_id},
    ).mappings().all()

    vocabulary_sets = [dict(row) for row in set_rows]

    return render_template(
        "lecturer/lesson_detail.html",
        lesson=lesson,
        course=course_info,
        can_edit_course=can_edit_course,
        vocabulary_sets=vocabulary_sets,
    )


@lecturer_bp.route("/courses/<int:course_id>/lessons/create", methods=["POST"])
@lecturer_required
def create_lesson(course_id):
    get_course(course_id, require_edit=True)
    lesson_name = request.form.get("lesson_name", "").strip()
    description = request.form.get("description", "").strip() or None
    theory_content = request.form.get("theory_content", "").strip() or None

    if not lesson_name or len(lesson_name) > 200:
        flash("Tên bài học là bắt buộc và không vượt quá 200 ký tự.", "danger")
        return redirect(url_for("lecturer.course_lessons", course_id=course_id))

    next_order = db.session.execute(
        text("SELECT COALESCE(MAX(lesson_order), 0) + 1 FROM lessons WHERE course_id=:course_id"),
        {"course_id": course_id},
    ).scalar()

    result = db.session.execute(
        text(
            """
            INSERT INTO lessons
                (course_id, lesson_name, description, theory_content, lesson_order, status)
            VALUES
                (:course_id, :lesson_name, :description, :theory_content, :lesson_order, 'DRAFT')
            """
        ),
        {
            "course_id": course_id,
            "lesson_name": lesson_name,
            "description": description,
            "theory_content": theory_content,
            "lesson_order": next_order,
        },
    )
    lesson_id = result.lastrowid
    db.session.commit()
    flash("Đã thêm bài học ở trạng thái Bản nháp. Tiếp tục hoàn thiện nội dung.", "success")
    return redirect(url_for("lecturer.edit_lesson", lesson_id=lesson_id))


# ========================================
# CHỈNH SỬA CHI TIẾT BÀI HỌC
# ========================================
@lecturer_bp.route("/lessons/<int:lesson_id>/edit", methods=["GET", "POST"])
@lecturer_required
def edit_lesson(lesson_id):
    lesson_row = db.session.execute(
        text(
            """
            SELECT lesson_id, course_id, lesson_name, description,
                   theory_content, lesson_order, status
            FROM lessons
            WHERE lesson_id = :lesson_id
            LIMIT 1
            """
        ),
        {"lesson_id": lesson_id},
    ).mappings().first()

    if not lesson_row:
        abort(404)

    course = get_course(lesson_row["course_id"], require_edit=True)
    lesson = dict(lesson_row)

    if request.method == "POST":
        lesson_name = request.form.get("lesson_name", "").strip()
        description = request.form.get("description", "").strip() or None
        theory_content = request.form.get("theory_content", "").strip() or None

        if not lesson_name or len(lesson_name) > 200:
            lesson.update({
                "lesson_name": lesson_name,
                "description": description,
                "theory_content": theory_content,
            })
            flash("Tên bài học là bắt buộc và không vượt quá 200 ký tự.", "danger")
            return render_template(
                "lecturer/lesson_form.html",
                course=course,
                lesson=lesson,
            )

        try:
            db.session.execute(
                text(
                    """
                    UPDATE lessons
                    SET lesson_name = :lesson_name,
                        description = :description,
                        theory_content = :theory_content
                    WHERE lesson_id = :lesson_id
                    """
                ),
                {
                    "lesson_name": lesson_name,
                    "description": description,
                    "theory_content": theory_content,
                    "lesson_id": lesson_id,
                },
            )
            db.session.commit()
        except Exception:
            db.session.rollback()
            flash("Không thể cập nhật bài học. Vui lòng thử lại.", "danger")
            return render_template(
                "lecturer/lesson_form.html",
                course=course,
                lesson=lesson,
            )

        flash("Đã cập nhật nội dung bài học.", "success")
        return redirect(
            url_for("lecturer.course_lessons", course_id=course["course_id"])
        )

    return render_template(
        "lecturer/lesson_form.html",
        course=course,
        lesson=lesson,
    )


# ========================================
# XUẤT BẢN BÀI HỌC
# ========================================
@lecturer_bp.post("/lessons/<int:lesson_id>/publish")
@lecturer_required
def publish_lesson(lesson_id):
    lesson = db.session.execute(
        text(
            """
            SELECT lesson_id, course_id, status
            FROM lessons
            WHERE lesson_id = :lesson_id
            LIMIT 1
            """
        ),
        {"lesson_id": lesson_id},
    ).mappings().first()

    if not lesson:
        abort(404)

    course = get_course(lesson["course_id"], require_edit=True)

    if course["status"] != "PUBLISHED":
        flash(
            "Chỉ có thể xuất bản bài học sau khi khóa học đã được xuất bản.",
            "warning",
        )
        return redirect(
            url_for("lecturer.course_lessons", course_id=lesson["course_id"])
        )

    if not is_valid_course_lesson(lesson_id, course["language_id"]):
        flash(
            "Bài học chưa hợp lệ. Hãy nhập nội dung lý thuyết hoặc gắn ít nhất "
            "một bộ Flashcard LECTURER có từ và nghĩa hợp lệ.",
            "warning",
        )
        return redirect(
            url_for("lecturer.course_lessons", course_id=lesson["course_id"])
        )

    if lesson["status"] == "PUBLISHED":
        flash("Bài học này đã được xuất bản.", "info")
        return redirect(
            url_for("lecturer.course_lessons", course_id=lesson["course_id"])
        )

    try:
        db.session.execute(
            text(
                """
                UPDATE lessons
                SET status = 'PUBLISHED'
                WHERE lesson_id = :lesson_id
                """
            ),
            {"lesson_id": lesson_id},
        )
        db.session.commit()
        flash("Bài học đã được xuất bản.", "success")
    except Exception:
        db.session.rollback()
        flash("Không thể xuất bản bài học do lỗi cơ sở dữ liệu.", "danger")

    return redirect(
        url_for("lecturer.course_lessons", course_id=lesson["course_id"])
    )


# ========================================
# ẨN BÀI HỌC
# ========================================
@lecturer_bp.post("/lessons/<int:lesson_id>/hide")
@lecturer_required
def hide_lesson(lesson_id):
    lesson = db.session.execute(
        text(
            """
            SELECT lesson_id, course_id, status
            FROM lessons
            WHERE lesson_id = :lesson_id
            LIMIT 1
            """
        ),
        {"lesson_id": lesson_id},
    ).mappings().first()

    if not lesson:
        abort(404)

    get_course(lesson["course_id"], require_edit=True)

    if lesson["status"] != "PUBLISHED":
        flash("Chỉ có thể ẩn bài học đang được xuất bản.", "warning")
        return redirect(
            url_for("lecturer.course_lessons", course_id=lesson["course_id"])
        )

    try:
        db.session.execute(
            text(
                """
                UPDATE lessons
                SET status = 'HIDDEN'
                WHERE lesson_id = :lesson_id
                  AND status = 'PUBLISHED'
                """
            ),
            {"lesson_id": lesson_id},
        )
        db.session.commit()
        flash(
            "Đã ẩn bài học. Nội dung và tiến độ học tập cũ vẫn được giữ lại.",
            "success",
        )
    except Exception:
        db.session.rollback()
        flash("Không thể ẩn bài học do lỗi cơ sở dữ liệu.", "danger")

    return redirect(
        url_for("lecturer.course_lessons", course_id=lesson["course_id"])
    )
