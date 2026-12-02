from datetime import datetime

from flask import (
    abort,
    current_app,
    flash,
    jsonify,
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


VALID_MEMORY_STATUSES = {
    "NOT_REMEMBERED",
    "LEARNING",
    "REMEMBERED",
}


def get_accessible_vocabulary_set(set_id: int):
    """
    Trả về bộ Flashcard mà Learner hiện tại được quyền học.

    PERSONAL: thuộc chính Learner.
    COMMON: đang hoạt động và được chia sẻ chung.
    LECTURER: phải gắn với bài học đã xuất bản trong khóa học đã xuất bản
              mà Learner được duyệt tham gia.
    """
    return db.session.execute(
        text(
            """
            SELECT
                vs.set_id,
                vs.set_name,
                vs.description,
                vs.set_type,
                vs.language_id,
                vs.topic_id,
                l.language_name,
                t.topic_name,
                (
                    SELECT GROUP_CONCAT(
                        DISTINCT c.course_name
                        ORDER BY c.course_name
                        SEPARATOR ' · '
                    )
                    FROM lesson_vocabulary_sets lvs2
                    JOIN lessons le2
                      ON le2.lesson_id = lvs2.lesson_id
                    JOIN courses c
                      ON c.course_id = le2.course_id
                    JOIN enrollments e2
                      ON e2.course_id = c.course_id
                    WHERE lvs2.set_id = vs.set_id
                      AND le2.status = 'PUBLISHED'
                      AND c.status = 'PUBLISHED'
                      AND e2.status = 'APPROVED'
                      AND e2.learner_user_id = :user_id
                ) AS course_names
            FROM vocabulary_sets vs
            JOIN languages l
              ON l.language_id = vs.language_id
            LEFT JOIN topics t
              ON t.topic_id = vs.topic_id
             AND t.language_id = vs.language_id
            WHERE vs.set_id = :set_id
              AND vs.status = 'ACTIVE'
              AND l.status = 'ACTIVE'
              AND (
                    (
                        vs.set_type = 'PERSONAL'
                        AND vs.owner_user_id = :user_id
                    )
                    OR vs.set_type = 'COMMON'
                    OR (
                        vs.set_type = 'LECTURER'
                        AND EXISTS (
                            SELECT 1
                            FROM lesson_vocabulary_sets lvs
                            JOIN lessons le
                              ON le.lesson_id = lvs.lesson_id
                            JOIN courses c
                              ON c.course_id = le.course_id
                            JOIN enrollments e
                              ON e.course_id = c.course_id
                            WHERE lvs.set_id = vs.set_id
                              AND le.status = 'PUBLISHED'
                              AND c.status = 'PUBLISHED'
                              AND e.status = 'APPROVED'
                              AND e.learner_user_id = :user_id
                        )
                    )
              )
            LIMIT 1
            """
        ),
        {
            "set_id": set_id,
            "user_id": current_user.user_id,
        },
    ).mappings().first()


def get_accessible_sets(search_text: str = ""):
    """Lấy danh sách các bộ Flashcard mà Learner có thể truy cập."""
    return db.session.execute(
        text(
            """
            SELECT
                vs.set_id,
                vs.set_name,
                vs.description,
                vs.set_type,
                l.language_name,
                t.topic_name,
                (
                    SELECT COUNT(*)
                    FROM vocabulary_items vi
                    WHERE vi.set_id = vs.set_id
                      AND vi.status = 'ACTIVE'
                      AND TRIM(vi.term) <> ''
                      AND TRIM(vi.meaning) <> ''
                ) AS card_count,
                (
                    SELECT GROUP_CONCAT(
                        DISTINCT c.course_name
                        ORDER BY c.course_name
                        SEPARATOR ' · '
                    )
                    FROM lesson_vocabulary_sets lvs
                    JOIN lessons le
                      ON le.lesson_id = lvs.lesson_id
                    JOIN courses c
                      ON c.course_id = le.course_id
                    JOIN enrollments e
                      ON e.course_id = c.course_id
                    WHERE lvs.set_id = vs.set_id
                      AND le.status = 'PUBLISHED'
                      AND c.status = 'PUBLISHED'
                      AND e.status = 'APPROVED'
                      AND e.learner_user_id = :user_id
                ) AS course_names
            FROM vocabulary_sets vs
            JOIN languages l
              ON l.language_id = vs.language_id
            LEFT JOIN topics t
              ON t.topic_id = vs.topic_id
             AND t.language_id = vs.language_id
            WHERE vs.status = 'ACTIVE'
              AND l.status = 'ACTIVE'
              AND (
                    (
                        vs.set_type = 'PERSONAL'
                        AND vs.owner_user_id = :user_id
                    )
                    OR vs.set_type = 'COMMON'
                    OR (
                        vs.set_type = 'LECTURER'
                        AND EXISTS (
                            SELECT 1
                            FROM lesson_vocabulary_sets lvs
                            JOIN lessons le
                              ON le.lesson_id = lvs.lesson_id
                            JOIN courses c
                              ON c.course_id = le.course_id
                            JOIN enrollments e
                              ON e.course_id = c.course_id
                            WHERE lvs.set_id = vs.set_id
                              AND le.status = 'PUBLISHED'
                              AND c.status = 'PUBLISHED'
                              AND e.status = 'APPROVED'
                              AND e.learner_user_id = :user_id
                        )
                    )
              )
              AND (
                    :keyword = ''
                    OR vs.set_name LIKE :like_keyword
                    OR COALESCE(vs.description, '') LIKE :like_keyword
                    OR l.language_name LIKE :like_keyword
                    OR COALESCE(t.topic_name, '') LIKE :like_keyword
                )
            HAVING card_count > 0
            ORDER BY
                CASE vs.set_type
                    WHEN 'PERSONAL' THEN 1
                    WHEN 'LECTURER' THEN 2
                    ELSE 3
                END,
                vs.set_name
            """
        ),
        {
            "user_id": current_user.user_id,
            "keyword": search_text,
            "like_keyword": f"%{search_text}%",
        },
    ).mappings().all()


@learner_bp.get("/dashboard")
@learner_required
def dashboard():
    keyword = request.args.get("q", "").strip()[:100]
    rows = get_accessible_sets(keyword)
    sets = [dict(row) for row in rows]

    summary = {
        "total_sets": len(sets),
        "total_cards": sum(int(row.get("card_count") or 0) for row in sets),
        "personal_sets": sum(1 for row in sets if row["set_type"] == "PERSONAL"),
        "course_sets": sum(1 for row in sets if row["set_type"] == "LECTURER"),
    }

    return render_template(
        "learner/dashboard.html",
        sets=sets,
        summary=summary,
        q=keyword,
    )


@learner_bp.get("/flashcards/<int:set_id>")
@learner_required
def study_flashcards(set_id):
    set_row = get_accessible_vocabulary_set(set_id)
    if not set_row:
        abort(404)

    rows = db.session.execute(
        text(
            """
            SELECT
                vi.item_id,
                vi.term,
                vi.meaning,
                vi.example,
                vi.image_url,
                vi.display_order,
                COALESCE(lp.memory_status, 'NEW') AS memory_status
            FROM vocabulary_items vi
            LEFT JOIN learning_progress lp
              ON lp.item_id = vi.item_id
             AND lp.user_id = :user_id
            WHERE vi.set_id = :set_id
              AND vi.status = 'ACTIVE'
              AND TRIM(vi.term) <> ''
              AND TRIM(vi.meaning) <> ''
            ORDER BY vi.display_order ASC, vi.item_id ASC
            """
        ),
        {
            "set_id": set_id,
            "user_id": current_user.user_id,
        },
    ).mappings().all()

    cards = [dict(row) for row in rows]
    if not cards:
        flash("Bộ Flashcard này hiện chưa có từ vựng hợp lệ để học.", "warning")
        return redirect(url_for("learner.dashboard"))

    return render_template(
        "learner/flashcard_study.html",
        flashcard_set=dict(set_row),
        cards=cards,
    )


@learner_bp.post("/flashcards/<int:set_id>/review")
@learner_required
def rate_flashcard(set_id):
    # Không tin item_id hoặc trạng thái gửi từ trình duyệt nếu chưa xác thực ở server.
    set_row = get_accessible_vocabulary_set(set_id)
    if not set_row:
        abort(404)

    payload = request.get_json(silent=True) or {}
    try:
        item_id = int(payload.get("item_id"))
    except (TypeError, ValueError):
        return jsonify({"ok": False, "message": "Flashcard không hợp lệ."}), 400

    new_status = str(payload.get("memory_status", "")).upper()
    if new_status not in VALID_MEMORY_STATUSES:
        return jsonify({"ok": False, "message": "Mức độ ghi nhớ không hợp lệ."}), 400

    try:
        duration_seconds = int(payload.get("duration_seconds", 0))
    except (TypeError, ValueError):
        duration_seconds = 0
    duration_seconds = max(0, min(duration_seconds, 7200))

    item_exists = db.session.execute(
        text(
            """
            SELECT item_id
            FROM vocabulary_items
            WHERE item_id = :item_id
              AND set_id = :set_id
              AND status = 'ACTIVE'
              AND TRIM(term) <> ''
              AND TRIM(meaning) <> ''
            LIMIT 1
            """
        ),
        {"item_id": item_id, "set_id": set_id},
    ).scalar()

    if not item_exists:
        return jsonify({"ok": False, "message": "Flashcard không tồn tại hoặc không còn hoạt động."}), 404

    reviewed_at = datetime.now()

    try:
        # Tạo tiến độ lần đầu ở trạng thái NEW; unique(user_id, item_id)
        # đảm bảo mỗi người học chỉ có một trạng thái hiện tại cho mỗi từ.
        db.session.execute(
            text(
                """
                INSERT IGNORE INTO learning_progress
                    (user_id, item_id, memory_status)
                VALUES
                    (:user_id, :item_id, 'NEW')
                """
            ),
            {
                "user_id": current_user.user_id,
                "item_id": item_id,
            },
        )

        progress = db.session.execute(
            text(
                """
                SELECT progress_id, memory_status
                FROM learning_progress
                WHERE user_id = :user_id
                  AND item_id = :item_id
                FOR UPDATE
                """
            ),
            {
                "user_id": current_user.user_id,
                "item_id": item_id,
            },
        ).mappings().first()

        if not progress:
            raise RuntimeError("Không thể khởi tạo tiến độ học Flashcard.")

        previous_status = progress["memory_status"] or "NEW"
        progress_id = progress["progress_id"]

        db.session.execute(
            text(
                """
                UPDATE learning_progress
                SET memory_status = :new_status,
                    last_reviewed_at = :reviewed_at,
                    updated_at = :reviewed_at
                WHERE progress_id = :progress_id
                """
            ),
            {
                "new_status": new_status,
                "reviewed_at": reviewed_at,
                "progress_id": progress_id,
            },
        )

        db.session.execute(
            text(
                """
                INSERT INTO review_sessions
                    (progress_id, previous_status, new_status,
                     reviewed_at, duration_seconds)
                VALUES
                    (:progress_id, :previous_status, :new_status,
                     :reviewed_at, :duration_seconds)
                """
            ),
            {
                "progress_id": progress_id,
                "previous_status": previous_status,
                "new_status": new_status,
                "reviewed_at": reviewed_at,
                "duration_seconds": duration_seconds,
            },
        )

        db.session.commit()
    except (SQLAlchemyError, RuntimeError):
        db.session.rollback()
        current_app.logger.exception("Không thể lưu tiến độ học Flashcard")
        return jsonify(
            {
                "ok": False,
                "message": "Không thể lưu tiến độ lúc này. Vui lòng thử lại.",
            }
        ), 500

    return jsonify(
        {
            "ok": True,
            "item_id": item_id,
            "previous_status": previous_status,
            "memory_status": new_status,
            "message": "Đã lưu mức độ ghi nhớ.",
        }
    )
