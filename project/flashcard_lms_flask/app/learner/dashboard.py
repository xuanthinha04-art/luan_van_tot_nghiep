"""Dashboard chính của Người học."""

from flask import flash, redirect, render_template, request, url_for
from flask_login import current_user
from sqlalchemy import text

from app.extensions import db

from .blueprint import learner_bp
from .common import learner_required
from .helpers import (
    get_accessible_sets,
    get_current_learning_language_id,
    get_published_courses,
)


@learner_bp.get("/dashboard")
@learner_required
def dashboard():

    # Lấy ngôn ngữ hiện tại của người học
    language_id = get_current_learning_language_id(
        current_user.user_id
    )

    # Chưa có ngôn ngữ hiện tại thì bắt buộc chọn trước
    if language_id is None:
        flash(
            "Vui lòng chọn ngôn ngữ học tập trước khi truy cập Dashboard.",
            "info"
        )
        return redirect(
            url_for("learner.learning_languages")
        )

    # Lấy từ khóa tìm kiếm
    keyword = request.args.get("q", "").strip()[:100]
    # Từ khóa tìm kiếm khóa học độc lập với thư viện Flashcard.
    course_keyword = request.args.get(
        "course_q", ""
    ).strip()[:100]

    # Chỉ lấy khóa học thuộc ngôn ngữ hiện tại của người học.
    courses = [
        dict(row)
        for row in get_published_courses(
            search_text=course_keyword,
            limit=10,
            language_id=language_id
        )
    ]

    # Chỉ lấy bộ Flashcard thuộc ngôn ngữ hiện tại
    rows = get_accessible_sets(
        language_id,
        keyword
    )

    sets = [dict(row) for row in rows]

    # Đếm số bộ từ cá nhân thuộc ngôn ngữ hiện tại.
    personal_set_count = db.session.execute(
        text(
            """
            SELECT COUNT(*)
            FROM vocabulary_sets
            WHERE set_type = 'PERSONAL'
            AND owner_user_id = :user_id
            AND language_id = :language_id
            AND status = 'ACTIVE'
            """
        ),
        {
            "user_id": current_user.user_id,
            "language_id": language_id,
        },
    ).scalar() or 0


    # Tổng hợp thống kê Dashboard.
    summary = {
        "total_sets": len(sets),

        "total_cards": sum(
            int(row.get("card_count") or 0)
            for row in sets
        ),

        "personal_sets": int(personal_set_count),

        "course_sets": sum(
            1 for row in sets
            if row["set_type"] == "LECTURER"
        ),
    }

    return render_template(
        "learner/dashboard.html",
        sets=sets,
        summary=summary,
        q=keyword,
        courses=courses,
        course_q=course_keyword,
    )
