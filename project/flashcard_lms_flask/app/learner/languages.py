"""Chọn ngôn ngữ học và cập nhật chủ đề của Người học."""

from flask import abort, current_app, flash, redirect, render_template, request, url_for
from flask_login import current_user
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from app.extensions import db

from .blueprint import learner_bp
from .common import learner_required


@learner_bp.get("/learning-languages")
@learner_required
def learning_languages():
    """Hiển thị các ngôn ngữ Learner đã chọn và các ngôn ngữ có thể đăng ký."""
    user_id = current_user.user_id

    try:
        # Các ngôn ngữ người học đã đăng ký. LEFT JOIN giữ được lựa chọn
        # trước đó kể cả khi chủ đề đã bị Admin chuyển sang INACTIVE.
        my_language_rows = db.session.execute(
            text(
                """
                SELECT
                    l.language_id,
                    l.language_name,
                    l.language_code,
                    l.description,
                    l.status AS language_status,
                    ull.selected_topic_id,
                    ull.is_current,
                    ull.started_at,
                    t.topic_name AS selected_topic_name,
                    t.status AS selected_topic_status
                FROM user_learning_languages AS ull
                JOIN languages AS l
                  ON l.language_id = ull.language_id
                LEFT JOIN topics AS t
                  ON t.language_id = ull.language_id
                 AND t.topic_id = ull.selected_topic_id
                WHERE ull.user_id = :user_id
                ORDER BY ull.is_current DESC, l.language_name ASC
                """
            ),
            {"user_id": user_id},
        ).mappings().all()

        # Các ngôn ngữ ACTIVE mà người học chưa đăng ký.
        available_language_rows = db.session.execute(
            text(
                """
                SELECT
                    l.language_id,
                    l.language_name,
                    l.language_code,
                    l.description
                FROM languages AS l
                WHERE l.status = 'ACTIVE'
                  AND NOT EXISTS (
                      SELECT 1
                      FROM user_learning_languages AS ull
                      WHERE ull.user_id = :user_id
                        AND ull.language_id = l.language_id
                  )
                ORDER BY l.language_name ASC
                """
            ),
            {"user_id": user_id},
        ).mappings().all()

        # Chỉ cung cấp chủ đề ACTIVE; điều kiện ghép theo language_id
        # bảo đảm một chủ đề luôn thuộc đúng ngôn ngữ.
        topic_rows = db.session.execute(
            text(
                """
                SELECT
                    topic_id,
                    language_id,
                    topic_name,
                    level
                FROM topics
                WHERE status = 'ACTIVE'
                ORDER BY language_id ASC, topic_name ASC
                """
            )
        ).mappings().all()

        topics_by_language = {}
        for row in topic_rows:
            topic = dict(row)
            topics_by_language.setdefault(topic["language_id"], []).append(topic)

        my_languages = [dict(row) for row in my_language_rows]
        available_languages = [dict(row) for row in available_language_rows]
        current_language = next(
            (item for item in my_languages if bool(item["is_current"])),
            None,
        )

    except SQLAlchemyError:
        db.session.rollback()
        current_app.logger.exception(
            "Không thể tải danh sách ngôn ngữ học tập của Learner %s", user_id
        )
        flash("Không thể tải danh sách ngôn ngữ học tập. Vui lòng thử lại.", "danger")
        return redirect(url_for("learner.dashboard"))

    return render_template(
        "learner/learning_languages.html",
        my_languages=my_languages,
        available_languages=available_languages,
        topics_by_language=topics_by_language,
        current_language=current_language,
    )


@learner_bp.post("/learning-languages/select")
@learner_required
def select_learning_language():
    """Đăng ký một ngôn ngữ mới hoặc chuyển sang ngôn ngữ đã đăng ký."""
    user_id = current_user.user_id

    try:
        language_id = int(request.form.get("language_id", ""))
        if language_id <= 0:
            raise ValueError
    except (TypeError, ValueError):
        flash("Vui lòng chọn một ngôn ngữ hợp lệ.", "warning")
        return redirect(url_for("learner.learning_languages"))

    try:
        # Khóa dòng users của người học để tuần tự hóa các thao tác chuyển
        # ngôn ngữ, tránh hai request đồng thời cùng đặt is_current = 1.
        user_row = db.session.execute(
            text(
                "SELECT user_id FROM users WHERE user_id = :user_id FOR UPDATE"
            ),
            {"user_id": user_id},
        ).first()
        if not user_row:
            db.session.rollback()
            abort(403)

        language = db.session.execute(
            text(
                """
                SELECT language_id
                FROM languages
                WHERE language_id = :language_id
                  AND status = 'ACTIVE'
                LIMIT 1
                """
            ),
            {"language_id": language_id},
        ).scalar()

        if not language:
            db.session.rollback()
            flash("Ngôn ngữ không tồn tại hoặc đã ngừng hoạt động.", "warning")
            return redirect(url_for("learner.learning_languages"))

        # Chỉ có một ngôn ngữ hiện tại cho mỗi người dùng.
        db.session.execute(
            text(
                """
                UPDATE user_learning_languages
                SET is_current = 0
                WHERE user_id = :user_id
                """
            ),
            {"user_id": user_id},
        )

        # PK ghép (user_id, language_id): nếu đã đăng ký thì chỉ bật lại
        # is_current, KHÔNG ghi đè selected_topic_id đã lưu trước đó.
        db.session.execute(
            text(
                """
                INSERT INTO user_learning_languages (
                    user_id,
                    language_id,
                    selected_topic_id,
                    is_current
                )
                VALUES (
                    :user_id,
                    :language_id,
                    NULL,
                    1
                )
                ON DUPLICATE KEY UPDATE
                    is_current = 1,
                    updated_at = CURRENT_TIMESTAMP
                """
            ),
            {
                "user_id": user_id,
                "language_id": language_id,
            },
        )

        db.session.commit()
        flash("Đã chuyển sang ngôn ngữ học tập được chọn.", "success")
        return redirect(url_for("learner.dashboard"))

    except SQLAlchemyError:
        db.session.rollback()
        current_app.logger.exception(
            "Không thể chọn ngôn ngữ %s cho Learner %s", language_id, user_id
        )
        flash("Không thể cập nhật ngôn ngữ học tập. Vui lòng thử lại.", "danger")

    return redirect(url_for("learner.learning_languages"))


@learner_bp.post("/learning-languages/<int:language_id>/topic")
@learner_required
def update_learning_topic(language_id):
    """Cập nhật chủ đề đã chọn cho một ngôn ngữ người học đã đăng ký."""
    user_id = current_user.user_id
    raw_topic_id = request.form.get("topic_id", "").strip()

    if raw_topic_id:
        try:
            topic_id = int(raw_topic_id)
            if topic_id <= 0:
                raise ValueError
        except (TypeError, ValueError):
            flash("Chủ đề được chọn không hợp lệ.", "warning")
            return redirect(url_for("learner.learning_languages"))
    else:
        topic_id = None

    try:
        # Khóa dòng cha để tránh xung đột khi người học đồng thời chuyển
        # ngôn ngữ và cập nhật chủ đề.
        user_row = db.session.execute(
            text(
                "SELECT user_id FROM users WHERE user_id = :user_id FOR UPDATE"
            ),
            {"user_id": user_id},
        ).first()
        if not user_row:
            db.session.rollback()
            abort(403)

        selected_language = db.session.execute(
            text(
                """
                SELECT ull.language_id
                FROM user_learning_languages AS ull
                JOIN languages AS l
                  ON l.language_id = ull.language_id
                WHERE ull.user_id = :user_id
                  AND ull.language_id = :language_id
                  AND l.status = 'ACTIVE'
                LIMIT 1
                FOR UPDATE
                """
            ),
            {
                "user_id": user_id,
                "language_id": language_id,
            },
        ).scalar()

        if not selected_language:
            db.session.rollback()
            flash("Bạn chưa đăng ký ngôn ngữ này hoặc ngôn ngữ đã ngừng hoạt động.", "warning")
            return redirect(url_for("learner.learning_languages"))

        if topic_id is not None:
            valid_topic = db.session.execute(
                text(
                    """
                    SELECT topic_id
                    FROM topics
                    WHERE topic_id = :topic_id
                      AND language_id = :language_id
                      AND status = 'ACTIVE'
                    LIMIT 1
                    """
                ),
                {
                    "topic_id": topic_id,
                    "language_id": language_id,
                },
            ).scalar()

            if not valid_topic:
                db.session.rollback()
                flash(
                    "Chủ đề không hoạt động hoặc không thuộc ngôn ngữ đã chọn.",
                    "warning",
                )
                return redirect(url_for("learner.learning_languages"))

        db.session.execute(
            text(
                """
                UPDATE user_learning_languages
                SET selected_topic_id = :topic_id,
                    updated_at = CURRENT_TIMESTAMP
                WHERE user_id = :user_id
                  AND language_id = :language_id
                """
            ),
            {
                "topic_id": topic_id,
                "user_id": user_id,
                "language_id": language_id,
            },
        )

        db.session.commit()
        flash("Đã lưu chủ đề học tập cho ngôn ngữ.", "success")

    except SQLAlchemyError:
        db.session.rollback()
        current_app.logger.exception(
            "Không thể cập nhật chủ đề cho Learner %s, language %s",
            user_id,
            language_id,
        )
        flash("Không thể lưu chủ đề học tập. Vui lòng thử lại.", "danger")

    return redirect(url_for("learner.learning_languages"))
