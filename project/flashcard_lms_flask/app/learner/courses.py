"""Khám phá khóa học và danh sách khóa học đã tham gia."""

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
from .common import learner_required
from .helpers import get_published_courses


@learner_bp.get("/courses")
@learner_required
def discover_courses():
    """Khám phá và lọc khóa học đã xuất bản."""

    keyword = request.args.get("q", "").strip()[:100]

    language_id = request.args.get("language_id", type=int)
    topic_id = request.args.get("topic_id", type=int)

    enrollment_filter = request.args.get(
        "enrollment_status", ""
    ).strip().upper()

    allowed_statuses = {
        "", "AVAILABLE", "PENDING", "APPROVED", "REJECTED"
    }

    if enrollment_filter not in allowed_statuses:
        enrollment_filter = ""

    try:
        courses = [
            dict(row)
            for row in get_published_courses(
                search_text=keyword,
                language_id=language_id,
                topic_id=topic_id,
                enrollment_filter=enrollment_filter,
            )
        ]

        all_courses = get_published_courses()

        languages = db.session.execute(
            text("""
                SELECT language_id, language_name
                FROM languages
                WHERE status = 'ACTIVE'
                ORDER BY language_name
            """)
        ).mappings().all()

        topics = db.session.execute(
            text("""
                SELECT topic_id, topic_name, language_id
                FROM topics
                WHERE status = 'ACTIVE'
                ORDER BY topic_name
            """)
        ).mappings().all()

        total_course_count = len(all_courses)

        open_course_count = sum(
            1 for row in all_courses
            if row["enrollment_status"]
            in ("AVAILABLE", "REJECTED", "CANCELLED")
        )

    except SQLAlchemyError:
        db.session.rollback()

        current_app.logger.exception(
            "Không thể tải trang khám phá khóa học."
        )

        flash(
            "Không thể tải danh sách khóa học. Vui lòng thử lại.",
            "danger"
        )

        return redirect(url_for("learner.dashboard"))

    return render_template(
        "learner/course_discovery.html",
        courses=courses,
        languages=[dict(row) for row in languages],
        topics=[dict(row) for row in topics],
        q=keyword,
        selected_language_id=language_id,
        selected_topic_id=topic_id,
        selected_status=enrollment_filter,
        total_course_count=total_course_count,
        open_course_count=open_course_count,
    )


@learner_bp.get("/my-courses")
@learner_required
def my_courses():
    """Hiển thị các khóa học người học đã được duyệt tham gia."""

    try:
        rows = db.session.execute(
            text("""
                SELECT
                    c.course_id,
                    c.course_name,
                    c.description,
                    c.language_id,
                    c.topic_id,
                    c.created_at,

                    l.language_name,
                    t.topic_name,

                    u.full_name AS lecturer_name,

                    (
                        SELECT COUNT(*)
                        FROM lessons le
                        WHERE le.course_id = c.course_id
                          AND le.status = 'PUBLISHED'
                    ) AS lesson_count,

                    (
                        SELECT COUNT(*)
                        FROM lesson_vocabulary_sets lvs
                        JOIN lessons le
                          ON le.lesson_id = lvs.lesson_id
                        WHERE le.course_id = c.course_id
                          AND le.status = 'PUBLISHED'
                    ) AS flashcard_set_count

                FROM courses c

                JOIN enrollments e
                  ON e.course_id = c.course_id

                JOIN languages l
                  ON l.language_id = c.language_id

                LEFT JOIN topics t
                  ON t.topic_id = c.topic_id
                 AND t.language_id = c.language_id

                JOIN users u
                  ON u.user_id = c.created_by_user_id

                WHERE e.learner_user_id = :user_id
                  AND e.status = 'APPROVED'
                  AND c.status = 'PUBLISHED'
                  AND l.status = 'ACTIVE'

                ORDER BY c.course_name ASC
            """),
            {
                "user_id": current_user.user_id,
            },
        ).mappings().all()

        courses = [dict(row) for row in rows]

    except SQLAlchemyError:
        db.session.rollback()

        current_app.logger.exception(
            "Không thể tải danh sách khóa học của Learner %s",
            current_user.user_id,
        )

        flash(
            "Không thể tải khóa học của bạn. Vui lòng thử lại.",
            "danger",
        )

        return redirect(url_for("learner.dashboard"))

    return render_template(
        "learner/my_courses.html",
        courses=courses,
    )

# ============================================================
# UC16.1 – CHI TIẾT KHÓA HỌC
# ============================================================
@learner_bp.get("/courses/<int:course_id>")
@learner_required
def course_detail(course_id):
    """Hiển thị thông tin chi tiết khóa học đã xuất bản."""

    try:
        row = db.session.execute(
            text("""
                SELECT
                    c.course_id,
                    c.course_name,
                    c.description,
                    c.language_id,
                    c.topic_id,
                    c.created_at,

                    l.language_name,
                    t.topic_name,

                    u.full_name AS lecturer_name,

                    (
                        SELECT COUNT(*)
                        FROM lessons le
                        WHERE le.course_id = c.course_id
                          AND le.status = 'PUBLISHED'
                    ) AS lesson_count,

                    (
                        SELECT COUNT(*)
                        FROM enrollments e2
                        WHERE e2.course_id = c.course_id
                          AND e2.status = 'APPROVED'
                    ) AS learner_count,

                    (
                        SELECT e.status
                        FROM enrollments e
                        WHERE e.course_id = c.course_id
                          AND e.learner_user_id = :user_id
                        ORDER BY e.enrollment_id DESC
                        LIMIT 1
                    ) AS enrollment_status,

                    (
                        SELECT e.enrollment_id
                        FROM enrollments e
                        WHERE e.course_id = c.course_id
                          AND e.learner_user_id = :user_id
                        ORDER BY e.enrollment_id DESC
                        LIMIT 1
                    ) AS latest_enrollment_id,

                    (
                        SELECT e.rejection_reason
                        FROM enrollments e
                        WHERE e.course_id = c.course_id
                          AND e.learner_user_id = :user_id
                        ORDER BY e.enrollment_id DESC
                        LIMIT 1
                    ) AS rejection_reason

                FROM courses c

                JOIN languages l
                  ON l.language_id = c.language_id

                LEFT JOIN topics t
                  ON t.topic_id = c.topic_id
                 AND t.language_id = c.language_id

                JOIN users u
                  ON u.user_id = c.created_by_user_id

                WHERE c.course_id = :course_id
                  AND c.status = 'PUBLISHED'
                  AND l.status = 'ACTIVE'

                LIMIT 1
            """),
            {
                "course_id": course_id,
                "user_id": current_user.user_id,
            },
        ).mappings().first()

        if not row:
            abort(404)

        course = dict(row)

        # Chưa từng đăng ký thì có thể gửi yêu cầu tham gia.
        if not course["enrollment_status"]:
            course["enrollment_status"] = "AVAILABLE"

        lessons = []

        # Chỉ tải danh sách bài học khi Learner đã được duyệt.
        if course["enrollment_status"] == "APPROVED":

            lesson_rows = db.session.execute(
                text("""
                    SELECT
                        lesson_id,
                        course_id,
                        lesson_name,
                        description,
                        lesson_order
                    FROM lessons
                    WHERE course_id = :course_id
                      AND status = 'PUBLISHED'
                    ORDER BY lesson_order ASC, lesson_id ASC
                """),
                {"course_id": course_id},
            ).mappings().all()

            lessons = [
                dict(item)
                for item in lesson_rows
            ]

    except SQLAlchemyError:
        db.session.rollback()

        current_app.logger.exception(
            "Không thể tải chi tiết khóa học %s cho Learner %s",
            course_id,
            current_user.user_id,
        )

        flash(
            "Không thể tải thông tin khóa học. Vui lòng thử lại.",
            "danger",
        )

        return redirect(
            url_for("learner.discover_courses")
        )

    return render_template(
        "learner/course_detail.html",
        course=course,
        lessons=lessons,
    )
# ============================================================
# UC16.2 – GỬI YÊU CẦU THAM GIA KHÓA HỌC
# ============================================================

@learner_bp.post("/courses/<int:course_id>/enroll")
@learner_required
def request_course_enrollment(course_id):
    """Gửi yêu cầu tham gia khóa học."""

    try:
        # Khóa bản ghi khóa học để tránh hai yêu cầu
        # đăng ký đồng thời tạo dữ liệu trùng.
        course_row = db.session.execute(
            text("""
                SELECT course_id
                FROM courses
                WHERE course_id = :course_id
                  AND status = 'PUBLISHED'
                FOR UPDATE
            """),
            {"course_id": course_id},
        ).first()

        if not course_row:
            db.session.rollback()
            abort(404)

        # Lấy yêu cầu mới nhất của người học với khóa học này.
        latest = db.session.execute(
            text("""
                SELECT enrollment_id, status
                FROM enrollments
                WHERE course_id = :course_id
                  AND learner_user_id = :user_id
                ORDER BY enrollment_id DESC
                LIMIT 1
                FOR UPDATE
            """),
            {
                "course_id": course_id,
                "user_id": current_user.user_id,
            },
        ).mappings().first()

        # Đã được duyệt: không cho đăng ký lại.
        if latest and latest["status"] == "APPROVED":
            db.session.rollback()

            flash(
                "Bạn đã được tham gia khóa học này.",
                "info",
            )

        # Đang chờ duyệt: không tạo bản ghi PENDING thứ hai.
        elif latest and latest["status"] == "PENDING":
            db.session.rollback()

            flash(
                "Yêu cầu tham gia của bạn đang chờ Giảng viên duyệt.",
                "info",
            )

        else:
            # Chưa đăng ký, đã bị từ chối hoặc đã hủy:
            # cho phép tạo yêu cầu mới.
            db.session.execute(
                text("""
                    INSERT INTO enrollments (
                        course_id,
                        learner_user_id,
                        status
                    )
                    VALUES (
                        :course_id,
                        :user_id,
                        'PENDING'
                    )
                """),
                {
                    "course_id": course_id,
                    "user_id": current_user.user_id,
                },
            )

            db.session.commit()

            flash(
                "Đã gửi yêu cầu tham gia. "
                "Vui lòng chờ Giảng viên phê duyệt.",
                "success",
            )

    except SQLAlchemyError:
        db.session.rollback()

        current_app.logger.exception(
            "Không thể gửi yêu cầu tham gia khóa học %s "
            "cho Learner %s",
            course_id,
            current_user.user_id,
        )

        flash(
            "Không thể gửi yêu cầu tham gia. Vui lòng thử lại.",
            "danger",
        )

    return redirect(
        url_for(
            "learner.course_detail",
            course_id=course_id,
        )
    )

# ============================================================
# UC16.3 – HỦY YÊU CẦU THAM GIA KHÓA HỌC
# ============================================================

@learner_bp.post("/enrollments/<int:enrollment_id>/cancel")
@learner_required
def cancel_course_enrollment(enrollment_id):
    """Chỉ chủ yêu cầu mới được hủy yêu cầu đang PENDING."""

    try:
        enrollment = db.session.execute(
            text("""
                SELECT
                    enrollment_id,
                    course_id,
                    status
                FROM enrollments
                WHERE enrollment_id = :enrollment_id
                  AND learner_user_id = :user_id
                FOR UPDATE
            """),
            {
                "enrollment_id": enrollment_id,
                "user_id": current_user.user_id,
            },
        ).mappings().first()

        if not enrollment:
            db.session.rollback()
            abort(404)

        course_id = enrollment["course_id"]

        if enrollment["status"] != "PENDING":
            db.session.rollback()

            flash(
                "Chỉ có thể hủy yêu cầu đang chờ duyệt.",
                "warning",
            )

        else:
            db.session.execute(
                text("""
                    UPDATE enrollments
                    SET status = 'CANCELLED'
                    WHERE enrollment_id = :enrollment_id
                      AND learner_user_id = :user_id
                      AND status = 'PENDING'
                """),
                {
                    "enrollment_id": enrollment_id,
                    "user_id": current_user.user_id,
                },
            )

            db.session.commit()

            flash(
                "Đã hủy yêu cầu tham gia khóa học.",
                "success",
            )

    except SQLAlchemyError:
        db.session.rollback()

        current_app.logger.exception(
            "Không thể hủy yêu cầu tham gia %s của Learner %s",
            enrollment_id,
            current_user.user_id,
        )

        flash(
            "Không thể hủy yêu cầu. Vui lòng thử lại.",
            "danger",
        )

        return redirect(
            url_for("learner.my_courses")
        )

    return redirect(
        url_for(
            "learner.course_detail",
            course_id=course_id,
        )
    )

# ============================================================
# HÀM KIỂM TRA QUYỀN TRUY CẬP KHÓA HỌC ĐÃ ĐƯỢC DUYỆT
# ============================================================

def get_approved_course_for_learner(course_id):
    """
    Chỉ trả về khóa học đã xuất bản mà người học hiện tại
    đã có yêu cầu tham gia ở trạng thái APPROVED.
    """

    return db.session.execute(
        text("""
            SELECT
                c.course_id,
                c.course_name,
                c.description,
                c.language_id,
                c.topic_id,

                l.language_name,
                t.topic_name,

                u.full_name AS lecturer_name

            FROM courses c

            JOIN languages l
              ON l.language_id = c.language_id

            LEFT JOIN topics t
              ON t.topic_id = c.topic_id
             AND t.language_id = c.language_id

            JOIN users u
              ON u.user_id = c.created_by_user_id

            WHERE c.course_id = :course_id
              AND c.status = 'PUBLISHED'
              AND l.status = 'ACTIVE'

              AND EXISTS (
                    SELECT 1
                    FROM enrollments e
                    WHERE e.course_id = c.course_id
                      AND e.learner_user_id = :user_id
                      AND e.status = 'APPROVED'
              )

            LIMIT 1
        """),
        {
            "course_id": course_id,
            "user_id": current_user.user_id,
        },
    ).mappings().first()

# ============================================================
# XEM CHI TIẾT BÀI HỌC THUỘC KHÓA HỌC
# ============================================================

@learner_bp.get(
    "/courses/<int:course_id>/lessons/<int:lesson_id>"
)
@learner_required
def course_lesson_detail(course_id, lesson_id):
    """
    Xem nội dung bài học đã xuất bản.
    Chỉ người học có enrollment APPROVED mới được truy cập.
    """

    try:
        # 1. Kiểm tra quyền tham gia khóa học.
        course_row = get_approved_course_for_learner(course_id)

        if not course_row:
            abort(404)

        course = dict(course_row)

        # 2. Lấy bài học thuộc đúng khóa học.
        lesson_row = db.session.execute(
            text("""
                SELECT
                    lesson_id,
                    course_id,
                    lesson_name,
                    description,
                    theory_content,
                    lesson_order
                FROM lessons
                WHERE lesson_id = :lesson_id
                  AND course_id = :course_id
                  AND status = 'PUBLISHED'
                LIMIT 1
            """),
            {
                "lesson_id": lesson_id,
                "course_id": course_id,
            },
        ).mappings().first()

        if not lesson_row:
            abort(404)

        lesson = dict(lesson_row)

        # 3. Lấy những bộ Flashcard đang hoạt động
        #    được liên kết với bài học.
        set_rows = db.session.execute(
            text("""
                SELECT
                    vs.set_id,
                    vs.set_name,
                    vs.description,

                    COUNT(
                        CASE
                            WHEN vi.status = 'ACTIVE'
                             AND TRIM(vi.term) <> ''
                             AND TRIM(vi.meaning) <> ''
                            THEN vi.item_id
                        END
                    ) AS card_count

                FROM lesson_vocabulary_sets lvs

                JOIN vocabulary_sets vs
                  ON vs.set_id = lvs.set_id

                LEFT JOIN vocabulary_items vi
                  ON vi.set_id = vs.set_id

                WHERE lvs.lesson_id = :lesson_id
                  AND vs.status = 'ACTIVE'

                GROUP BY
                    vs.set_id,
                    vs.set_name,
                    vs.description,
                    lvs.display_order

                ORDER BY
                    lvs.display_order ASC,
                    vs.set_id ASC
            """),
            {"lesson_id": lesson_id},
        ).mappings().all()

        flashcard_sets = [
            dict(item)
            for item in set_rows
        ]

        # 4. Kiểm tra ngôn ngữ hiện tại của người học.
        from .helpers import get_current_learning_language_id

        current_language_id = get_current_learning_language_id(
            current_user.user_id
        )

    except SQLAlchemyError:
        db.session.rollback()

        current_app.logger.exception(
            "Không thể tải bài học %s của khóa học %s "
            "cho Learner %s",
            lesson_id,
            course_id,
            current_user.user_id,
        )

        flash(
            "Không thể tải nội dung bài học. Vui lòng thử lại.",
            "danger",
        )

        return redirect(
            url_for(
                "learner.course_detail",
                course_id=course_id,
            )
        )

    return render_template(
        "learner/course_lesson_detail.html",
        course=course,
        lesson=lesson,
        flashcard_sets=flashcard_sets,
        current_language_id=current_language_id,
    )