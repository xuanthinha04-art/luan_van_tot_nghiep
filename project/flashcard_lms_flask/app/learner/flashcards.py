"""Học Flashcard và lưu trạng thái ghi nhớ của Người học."""

from datetime import datetime

from flask import abort, current_app, flash, jsonify, redirect, render_template, request, url_for
from flask_login import current_user
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from app.extensions import db

from .blueprint import learner_bp
from .common import learner_required
from .helpers import VALID_MEMORY_STATUSES, get_accessible_vocabulary_set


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
