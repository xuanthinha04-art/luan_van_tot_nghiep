"""
UC06 - Luyện tập và kiểm tra từ vựng cá nhân.

Hỗ trợ:
- MULTIPLE_CHOICE: Trắc nghiệm.
- FILL_IN_BLANK: Điền từ.
- MATCHING: Ghép từ với nghĩa.
"""

import random
import re
import unicodedata

from datetime import datetime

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


# =========================================
# CẤU HÌNH UC06
# =========================================

PRACTICE_QUESTION_TYPES = {
    "MULTIPLE_CHOICE",
    "FILL_IN_BLANK",
    "MATCHING",
}

PRACTICE_MIN_QUESTIONS = 1
PRACTICE_MAX_QUESTIONS = 30

MATCHING_ITEMS_PER_QUESTION = 4

def normalize_practice_answer(value):
    """
    Chuẩn hóa câu trả lời trước khi so sánh.

    - Chuyển chữ thường.
    - Bỏ dấu tiếng Việt.
    - Loại bỏ khoảng trắng thừa.
    - Chuẩn hóa khoảng trắng giữa các từ.
    """

    if value is None:
        return ""

    value = str(value).strip().lower()

    value = unicodedata.normalize("NFKD", value)

    value = "".join(
        char
        for char in value
        if not unicodedata.combining(char)
    )

    value = re.sub(r"\s+", " ", value)

    return value

def get_practice_source_set(set_id):
    """
    Lấy bộ Flashcard mà Learner hiện tại được phép dùng trong UC06.

    Không cho phép truy cập bộ từ cá nhân của tài khoản khác.
    Bộ Flashcard của Lecturer phải thuộc bài học và khóa học
    đã xuất bản, đồng thời Learner phải được duyệt tham gia.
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
                t.topic_name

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
def get_practice_source_items(set_id):
    """
    Lấy các từ vựng đang hoạt động trong bộ Flashcard.

    Chỉ lấy từ có cả term và meaning hợp lệ.
    """

    rows = db.session.execute(
        text(
            """
            SELECT
                item_id,
                term,
                meaning,
                example

            FROM vocabulary_items

            WHERE set_id = :set_id
              AND status = 'ACTIVE'
              AND TRIM(term) <> ''
              AND TRIM(meaning) <> ''

            ORDER BY display_order ASC, item_id ASC
            """
        ),
        {"set_id": set_id},
    ).mappings().all()

    return [dict(row) for row in rows]

@learner_bp.get("/practice")
@learner_required
def practice_index():
    """
    UC06.1 và UC06.2:
    Hiển thị nguồn từ vựng, thiết lập bài luyện tập
    và lịch sử luyện tập của Learner hiện tại.
    """

    try:
        sets = db.session.execute(
            text(
                """
                SELECT
                    vs.set_id,
                    vs.set_name,
                    vs.description,
                    vs.set_type,
                    vs.language_id,
                    l.language_name,
                    t.topic_name,
                    COUNT(vi.item_id) AS item_count

                FROM vocabulary_sets vs

                JOIN languages l
                  ON l.language_id = vs.language_id

                LEFT JOIN topics t
                  ON t.topic_id = vs.topic_id
                 AND t.language_id = vs.language_id

                LEFT JOIN vocabulary_items vi
                  ON vi.set_id = vs.set_id
                 AND vi.status = 'ACTIVE'
                 AND TRIM(vi.term) <> ''
                 AND TRIM(vi.meaning) <> ''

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

                GROUP BY
                    vs.set_id,
                    vs.set_name,
                    vs.description,
                    vs.set_type,
                    vs.language_id,
                    l.language_name,
                    t.topic_name

                HAVING COUNT(vi.item_id) > 0

                ORDER BY
                    l.language_name,
                    vs.set_type,
                    vs.set_name
                """
            ),
            {"user_id": current_user.user_id},
        ).mappings().all()

        history = db.session.execute(
            text(
                """
                SELECT
                    aa.attempt_id,
                    aa.assessment_id,
                    a.assessment_name,
                    a.question_type,
                    a.source_type,
                    a.source_set_id,
                    aa.total_questions,
                    aa.correct_answers,
                    aa.score,
                    aa.total_points,
                    aa.status,
                    aa.started_at,
                    aa.submitted_at

                FROM assessment_attempts aa

                JOIN assessments a
                  ON a.assessment_id = aa.assessment_id

                WHERE aa.user_id = :user_id
                  AND a.assessment_type = 'PRACTICE'

                ORDER BY aa.started_at DESC

                LIMIT 20
                """
            ),
            {"user_id": current_user.user_id},
        ).mappings().all()

        selected_set_id = request.args.get("set_id", type=int)

        # Chỉ chấp nhận bộ từ đã xuất hiện trong danh sách nguồn
        # mà tài khoản hiện tại có quyền truy cập.
        if selected_set_id and not any(
            int(row["set_id"]) == selected_set_id
            for row in sets
        ):
            abort(404)

        return render_template(
            "learner/practice/index.html",
            vocabulary_sets=[dict(row) for row in sets],
            history=[dict(row) for row in history],
            question_types=sorted(PRACTICE_QUESTION_TYPES),
            selected_set_id=selected_set_id,
        )

    except SQLAlchemyError:
        db.session.rollback()

        current_app.logger.exception(
            "Không thể tải danh sách nguồn luyện tập UC06."
        )

        flash(
            "Không thể tải dữ liệu luyện tập. Vui lòng thử lại.",
            "danger",
        )

        return redirect(url_for("learner.dashboard"))

def build_matching_groups(items, question_count=None):
    """
    Chia toàn bộ Flashcard thành các nhóm ghép.

    - Tối đa 4 cặp trong một nhóm.
    - Nếu nhóm cuối chỉ còn 1 từ thì gộp vào nhóm trước.
    - Không bỏ sót Flashcard.
    """

    pool = list(items)
    random.shuffle(pool)

    groups = [
        pool[index:index + MATCHING_ITEMS_PER_QUESTION]
        for index in range(0, len(pool), MATCHING_ITEMS_PER_QUESTION)
    ]

    # Không thể tạo bài ghép có ý nghĩa nếu chỉ có 1 từ.
    if len(groups) == 1 and len(groups[0]) < 2:
        return []

    # Nếu dư đúng 1 từ, gộp vào nhóm ngay trước.
    if len(groups) > 1 and len(groups[-1]) == 1:
        last_group = groups.pop()
        groups[-1].extend(last_group)

    return groups

def create_practice_questions( assessment_id,
    items, question_type, question_count,):
    """
    Tạo câu hỏi và đáp án cho một bài luyện tập UC06.
    """

    created_count = 0
    total_points = 0

    # =====================================
    # MATCHING - GHÉP TỪ
    # =====================================

    if question_type == "MATCHING":

        groups = build_matching_groups(items)

        if not groups:
            raise ValueError(
                "Cần ít nhất 2 Flashcard để tạo bài ghép từ."
            )

        for order, group in enumerate(groups, start=1):

            group_points = len(group)

            result = db.session.execute(
                text("""
                    INSERT INTO questions (
                        assessment_id,
                        question_content,
                        explanation,
                        points,
                        display_order
                    )
                    VALUES (
                        :assessment_id,
                        :content,
                        :explanation,
                        :points,
                        :display_order
                    )
                """),
                {
                    "assessment_id": assessment_id,
                    "content": (
                        "Ghép các từ vựng bên trái với "
                        "nghĩa tương ứng bên phải."
                    ),
                    "explanation": (
                        f"Nhóm này có {len(group)} cặp từ-nghĩa."
                    ),
                    "points": group_points,
                    "display_order": order,
                },
            )

            question_id = result.lastrowid

            for pair_order, item in enumerate(group, start=1):

                db.session.execute(
                    text("""
                        INSERT INTO question_matching_pairs (
                            question_id,
                            left_content,
                            right_content,
                            display_order
                        )
                        VALUES (
                            :question_id,
                            :left_content,
                            :right_content,
                            :display_order
                        )
                    """),
                    {
                        "question_id": question_id,
                        "left_content": item["term"],
                        "right_content": item["meaning"],
                        "display_order": pair_order,
                    },
                )

            created_count += 1
            total_points += group_points

        return created_count, total_points


    # =====================================
    # MULTIPLE CHOICE / FILL IN BLANK
    # =====================================

    selected_items = random.sample(items, question_count)

    for order, item in enumerate(selected_items, start=1):

        if question_type == "MULTIPLE_CHOICE":
            content = (
                f"Chọn nghĩa chính xác của từ: {item['term']}"
            )
            explanation = (
                f"{item['term']}: {item['meaning']}"
            )

        elif question_type == "FILL_IN_BLANK":
            content = (
                "Nhập từ vựng tương ứng với nghĩa: "
                f"{item['meaning']}"
            )
            explanation = f"Đáp án: {item['term']}"

        else:
            raise ValueError("Dạng câu hỏi không hợp lệ.")

        result = db.session.execute(
            text("""
                INSERT INTO questions (
                    assessment_id,
                    question_content,
                    explanation,
                    points,
                    display_order
                )
                VALUES (
                    :assessment_id,
                    :content,
                    :explanation,
                    1.00,
                    :display_order
                )
            """),
            {
                "assessment_id": assessment_id,
                "content": content,
                "explanation": explanation,
                "display_order": order,
            },
        )

        question_id = result.lastrowid

        if question_type == "MULTIPLE_CHOICE":

            correct_meaning = item["meaning"]
            choices = [correct_meaning]
            seen = {
                normalize_practice_answer(correct_meaning)
            }

            distractors = list(items)
            random.shuffle(distractors)

            for candidate in distractors:
                normalized = normalize_practice_answer(
                    candidate["meaning"]
                )

                if normalized and normalized not in seen:
                    choices.append(candidate["meaning"])
                    seen.add(normalized)

                if len(choices) == 4:
                    break

            random.shuffle(choices)

            for option_order, option in enumerate(choices, start=1):
                db.session.execute(
                    text("""
                        INSERT INTO question_options (
                            question_id,
                            option_content,
                            is_correct,
                            display_order
                        )
                        VALUES (
                            :question_id,
                            :content,
                            :is_correct,
                            :display_order
                        )
                    """),
                    {
                        "question_id": question_id,
                        "content": option,
                        "is_correct": int(option == correct_meaning),
                        "display_order": option_order,
                    },
                )

        else:
            db.session.execute(
                text("""
                    INSERT INTO question_expected_answers (
                        question_id,
                        answer_content,
                        is_primary
                    )
                    VALUES (
                        :question_id,
                        :answer_content,
                        1
                    )
                """),
                {
                    "question_id": question_id,
                    "answer_content": item["term"],
                },
            )

        created_count += 1
        total_points += 1

    return created_count, total_points


def create_practice_attempt(
    assessment_id,
    total_questions,
    total_points,
):
    """
    Tạo lượt làm bài mới cho Learner hiện tại.
    """

    previous_number = db.session.execute(
        text(
            """
            SELECT COALESCE(MAX(attempt_number), 0)
            FROM assessment_attempts
            WHERE assessment_id = :assessment_id
              AND user_id = :user_id
            """
        ),
        {
            "assessment_id": assessment_id,
            "user_id": current_user.user_id,
        },
    ).scalar()

    attempt_number = int(previous_number or 0) + 1

    result = db.session.execute(
        text(
            """
            INSERT INTO assessment_attempts (
                assessment_id,
                user_id,
                attempt_number,
                status,
                total_questions,
                correct_answers,
                score,
                total_points,
                duration_seconds
            )
            VALUES (
                :assessment_id,
                :user_id,
                :attempt_number,
                'IN_PROGRESS',
                :total_questions,
                0,
                0,
                :total_points,
                0
            )
            """
        ),
        {
            "assessment_id": assessment_id,
            "user_id": current_user.user_id,
            "attempt_number": attempt_number,
            "total_questions": total_questions,
            "total_points": total_points,
        },
    )

    return result.lastrowid


@learner_bp.post("/practice/create")
@learner_required
def create_practice():
    """
    UC06: Tạo bài luyện tập từ toàn bộ Flashcard
    hợp lệ trong bộ mà Learner được phép truy cập.

    Số câu hỏi được xác định tự động:
    - Trắc nghiệm: mỗi từ là một câu.
    - Điền từ: mỗi từ là một câu.
    - Ghép từ: chia toàn bộ từ thành các nhóm ghép.
    """

    # =====================================
    # 1. LẤY VÀ KIỂM TRA NGUỒN FLASHCARD
    # =====================================

    try:
        set_id = int(request.form.get("set_id", "0"))

        if set_id <= 0:
            raise ValueError

    except (TypeError, ValueError):
        flash("Bộ Flashcard được chọn không hợp lệ.", "danger")
        return redirect(url_for("learner.practice_index"))

    question_type = (
        request.form.get("question_type", "")
        .strip()
        .upper()
    )

    if question_type not in PRACTICE_QUESTION_TYPES:
        flash("Dạng câu hỏi không hợp lệ.", "danger")
        return redirect(
            url_for("learner.practice_index", set_id=set_id)
        )

    try:
        # =====================================
        # 2. XÁC MINH QUYỀN TRUY CẬP
        # =====================================

        source_set = get_practice_source_set(set_id)

        if not source_set:
            abort(404)

        # =====================================
        # 3. LẤY TOÀN BỘ FLASHCARD HỢP LỆ
        # =====================================

        items = get_practice_source_items(set_id)

        if not items:
            flash(
                "Bộ Flashcard chưa có từ vựng hợp lệ để luyện tập.",
                "warning",
            )
            return redirect(
                url_for("learner.practice_index", set_id=set_id)
            )

        # Đây là điểm sửa lỗi:
        # Không lấy question_count từ form nữa.
        # Tự động lấy số lượng từ thực tế trong Database.
        question_count = len(items)

        # =====================================
        # 4. KIỂM TRA ĐIỀU KIỆN TẠO BÀI
        # =====================================

        if question_type == "MULTIPLE_CHOICE":

            unique_meanings = {
                normalize_practice_answer(item["meaning"])
                for item in items
            }

            if len(unique_meanings) < 2:
                flash(
                    "Không đủ nghĩa khác nhau để tạo bài trắc nghiệm.",
                    "warning",
                )
                return redirect(
                    url_for("learner.practice_index", set_id=set_id)
                )

        if question_type == "MATCHING":

            matching_groups = build_matching_groups(items)

            if not matching_groups:
                flash(
                    "Cần ít nhất 2 Flashcard để tạo bài ghép từ.",
                    "warning",
                )
                return redirect(
                    url_for("learner.practice_index", set_id=set_id)
                )

            # Mỗi nhóm ghép là một câu hỏi.
            expected_question_count = len(matching_groups)

        else:
            # Trắc nghiệm và điền từ:
            # Mỗi Flashcard tương ứng một câu hỏi.
            expected_question_count = question_count

        # =====================================
        # 5. XÁC ĐỊNH NGUỒN
        # =====================================

        source_type = (
            "COURSE"
            if source_set["set_type"] == "LECTURER"
            else source_set["set_type"]
        )

        assessment_name = (
            f"Luyện tập - {source_set['set_name']} "
            f"- {datetime.now().strftime('%d/%m/%Y %H:%M')}"
        )[:200]

        # =====================================
        # 6. TẠO ASSESSMENT
        # =====================================

        assessment_result = db.session.execute(
            text(
                """
                INSERT INTO assessments (
                    assessment_name,
                    description,
                    assessment_type,
                    question_type,
                    course_id,
                    topic_id,
                    created_by_user_id,
                    duration_minutes,
                    total_points,
                    status,
                    source_type,
                    source_set_id
                )
                VALUES (
                    :assessment_name,
                    :description,
                    'PRACTICE',
                    :question_type,
                    NULL,
                    :topic_id,
                    :user_id,
                    NULL,
                    0,
                    'PUBLISHED',
                    :source_type,
                    :source_set_id
                )
                """
            ),
            {
                "assessment_name": assessment_name,
                "description": (
                    f"Bài luyện tập sử dụng toàn bộ "
                    f"{question_count} Flashcard từ bộ "
                    f"{source_set['set_name']}."
                ),
                "question_type": question_type,
                "topic_id": source_set["topic_id"],
                "user_id": current_user.user_id,
                "source_type": source_type,
                "source_set_id": set_id,
            },
        )

        assessment_id = assessment_result.lastrowid

        # =====================================
        # 7. TẠO CÂU HỎI
        # =====================================

        created_count, total_points = create_practice_questions(
            assessment_id=assessment_id,
            items=items,
            question_type=question_type,
            question_count=question_count,
        )

        if created_count != expected_question_count:
            raise ValueError(
                "Số câu hỏi được tạo không đúng với số lượng dự kiến."
            )

        # =====================================
        # 8. CẬP NHẬT TỔNG ĐIỂM
        # =====================================

        db.session.execute(
            text(
                """
                UPDATE assessments
                SET total_points = :total_points,
                    updated_at = NOW()
                WHERE assessment_id = :assessment_id
                """
            ),
            {
                "total_points": total_points,
                "assessment_id": assessment_id,
            },
        )

        # =====================================
        # 9. TẠO LƯỢT LÀM BÀI
        # =====================================

        attempt_id = create_practice_attempt(
            assessment_id=assessment_id,
            total_questions=created_count,
            total_points=total_points,
        )

        # =====================================
        # 10. LƯU TOÀN BỘ TRANSACTION
        # =====================================

        db.session.commit()

        flash(
            f"Đã tạo bài luyện tập từ {question_count} Flashcard.",
            "success",
        )

        return redirect(
            url_for(
                "learner.practice_attempt",
                attempt_id=attempt_id,
            )
        )

    except ValueError as exc:
        db.session.rollback()

        flash(str(exc), "warning")

        return redirect(
            url_for(
                "learner.practice_index",
                set_id=set_id,
            )
        )

    except SQLAlchemyError:
        db.session.rollback()

        current_app.logger.exception(
            "Lỗi tạo bài luyện tập UC06, set_id=%s, user_id=%s",
            set_id,
            current_user.user_id,
        )

        flash(
            "Không thể tạo bài luyện tập. "
            "Vui lòng kiểm tra dữ liệu và thử lại.",
            "danger",
        )

        return redirect(
            url_for(
                "learner.practice_index",
                set_id=set_id,
            )
        )


def get_owned_practice_attempt(attempt_id):
    """
    Lấy lượt làm bài UC06 thuộc tài khoản hiện tại.

    Không cho phép xem lượt làm của người dùng khác.
    """

    return db.session.execute(
        text(
            """
            SELECT
                aa.attempt_id,
                aa.assessment_id,
                aa.user_id,
                aa.attempt_number,
                aa.started_at,
                aa.submitted_at,
                aa.status,
                aa.total_questions,
                aa.correct_answers,
                aa.score,
                aa.total_points,
                aa.duration_seconds,

                a.assessment_name,
                a.question_type,
                a.source_type,
                a.source_set_id

            FROM assessment_attempts aa

            JOIN assessments a
              ON a.assessment_id = aa.assessment_id

            WHERE aa.attempt_id = :attempt_id
              AND aa.user_id = :user_id
              AND a.assessment_type = 'PRACTICE'

            LIMIT 1
            """
        ),
        {
            "attempt_id": attempt_id,
            "user_id": current_user.user_id,
        },
    ).mappings().first()

@learner_bp.get("/practice/attempt/<int:attempt_id>")
@learner_required
def practice_attempt(attempt_id):
    """
    UC06.4: Hiển thị bài luyện tập đang làm.
    """

    attempt = get_owned_practice_attempt(attempt_id)

    if not attempt:
        abort(404)

    if attempt["status"] != "IN_PROGRESS":
        return redirect(
            url_for(
                "learner.practice_result",
                attempt_id=attempt_id,
            )
        )

    try:
        question_rows = db.session.execute(
            text(
                """
                SELECT
                    question_id,
                    question_content,
                    points,
                    display_order

                FROM questions

                WHERE assessment_id = :assessment_id

                ORDER BY display_order ASC, question_id ASC
                """
            ),
            {"assessment_id": attempt["assessment_id"]},
        ).mappings().all()

        questions = []

        for row in question_rows:
            question = dict(row)

            if attempt["question_type"] == "MULTIPLE_CHOICE":

                options = db.session.execute(
                    text(
                        """
                        SELECT
                            option_id,
                            option_content,
                            display_order

                        FROM question_options

                        WHERE question_id = :question_id

                        ORDER BY display_order ASC, option_id ASC
                        """
                    ),
                    {"question_id": question["question_id"]},
                ).mappings().all()

                question["options"] = [
                    dict(option) for option in options
                ]

                question["matching_pairs"] = []
                question["matching_options"] = []

            elif attempt["question_type"] == "MATCHING":

                pairs = db.session.execute(
                    text(
                        """
                        SELECT
                            pair_id,
                            left_content,
                            right_content,
                            display_order

                        FROM question_matching_pairs

                        WHERE question_id = :question_id

                        ORDER BY display_order ASC, pair_id ASC
                        """
                    ),
                    {"question_id": question["question_id"]},
                ).mappings().all()

                pair_list = [
                    dict(pair) for pair in pairs
                ]

                right_options = [
                    pair["right_content"]
                    for pair in pair_list
                ]

                random.shuffle(right_options)

                question["matching_pairs"] = pair_list
                question["matching_options"] = right_options
                question["options"] = []

            else:
                question["options"] = []
                question["matching_pairs"] = []
                question["matching_options"] = []

            questions.append(question)

        if not questions:
            flash(
                "Bài luyện tập hiện không có câu hỏi.",
                "warning",
            )
            return redirect(url_for("learner.practice_index"))

        return render_template(
            "learner/practice/attempt.html",
            attempt=dict(attempt),
            questions=questions,
        )

    except SQLAlchemyError:
        db.session.rollback()

        current_app.logger.exception(
            "Không thể tải câu hỏi UC06, attempt_id=%s",
            attempt_id,
        )

        flash(
            "Không thể tải bài luyện tập.",
            "danger",
        )

        return redirect(url_for("learner.practice_index"))

@learner_bp.post("/practice/attempt/<int:attempt_id>/submit")
@learner_required
def submit_practice(attempt_id):
    """
    UC06.5 và UC06.6:
    Lưu câu trả lời và tự động chấm bài luyện tập.
    """

    attempt = get_owned_practice_attempt(attempt_id)

    if not attempt:
        abort(404)

    if attempt["status"] != "IN_PROGRESS":
        flash(
            "Bài luyện tập này đã được nộp, không thể chỉnh sửa.",
            "warning",
        )
        return redirect(
            url_for(
                "learner.practice_result",
                attempt_id=attempt_id,
            )
        )

    assessment_id = attempt["assessment_id"]
    question_type = attempt["question_type"]

    if question_type not in PRACTICE_QUESTION_TYPES:
        abort(400)

    try:
        questions = db.session.execute(
            text(
                """
                SELECT
                    question_id,
                    points

                FROM questions

                WHERE assessment_id = :assessment_id

                ORDER BY display_order ASC
                """
            ),
            {"assessment_id": assessment_id},
        ).mappings().all()

        if not questions:
            raise ValueError("Bài luyện tập không có câu hỏi.")

        correct_questions = 0
        total_score = 0.0

        # =====================================
        # DUYỆT TỪNG CÂU HỎI
        # =====================================

        for question in questions:

            question_id = question["question_id"]
            question_points = float(question["points"] or 0)

            selected_option_id = None
            answer_content = None
            matching_summary = None

            is_correct = False
            awarded_score = 0.0
            grading_status = "AUTO_GRADED"

            # =================================
            # 1. TRẮC NGHIỆM
            # =================================

            if question_type == "MULTIPLE_CHOICE":

                raw_option_id = request.form.get(
                    f"answer_{question_id}",
                    "",
                ).strip()

                if raw_option_id:
                    try:
                        option_id = int(raw_option_id)
                    except ValueError:
                        option_id = None

                    if option_id is not None:
                        option = db.session.execute(
                            text(
                                """
                                SELECT
                                    option_id,
                                    is_correct

                                FROM question_options

                                WHERE option_id = :option_id
                                  AND question_id = :question_id

                                LIMIT 1
                                """
                            ),
                            {
                                "option_id": option_id,
                                "question_id": question_id,
                            },
                        ).mappings().first()

                        if option:
                            selected_option_id = option["option_id"]
                            is_correct = bool(option["is_correct"])

                if is_correct:
                    awarded_score = question_points
                    correct_questions += 1

            # =================================
            # 2. ĐIỀN TỪ
            # =================================

            elif question_type == "FILL_IN_BLANK":

                answer_content = request.form.get(
                    f"answer_{question_id}",
                    "",
                ).strip()

                expected_rows = db.session.execute(
                    text(
                        """
                        SELECT answer_content

                        FROM question_expected_answers

                        WHERE question_id = :question_id
                        """
                    ),
                    {"question_id": question_id},
                ).scalars().all()

                normalized_answer = normalize_practice_answer(
                    answer_content
                )

                normalized_expected = {
                    normalize_practice_answer(expected)
                    for expected in expected_rows
                }

                is_correct = (
                    bool(normalized_answer)
                    and normalized_answer in normalized_expected
                )

                if is_correct:
                    awarded_score = question_points
                    correct_questions += 1

                # Hiện tại chỉ chấm theo đáp án chuẩn/biến thể đã lưu.
                # Chưa gọi AI khi chưa tích hợp kiểm tra gói và quota.

            # =================================
            # 3. GHÉP TỪ
            # =================================

            elif question_type == "MATCHING":

                pairs = db.session.execute(
                    text(
                        """
                        SELECT
                            pair_id,
                            right_content

                        FROM question_matching_pairs

                        WHERE question_id = :question_id

                        ORDER BY display_order ASC
                        """
                    ),
                    {"question_id": question_id},
                ).mappings().all()

                if not pairs:
                    raise ValueError(
                        f"Câu hỏi {question_id} chưa có cặp ghép."
                    )

                valid_right_contents = {
                    pair["right_content"]
                    for pair in pairs
                }

                used_right_contents = set()
                correct_pairs = 0

                matching_records = []

                for pair in pairs:

                    left_pair_id = pair["pair_id"]

                    selected_right_content = request.form.get(
                        f"match_{question_id}_{left_pair_id}",
                        "",
                    ).strip()

                    if not selected_right_content:
                        continue

                    # Phải là một trong các nghĩa của câu hỏi.
                    if (
                        selected_right_content
                        not in valid_right_contents
                    ):
                        continue

                    # Một nghĩa chỉ được sử dụng một lần.
                    if selected_right_content in used_right_contents:
                        continue

                    right_pair = next(
                        (
                            candidate
                            for candidate in pairs
                            if candidate["right_content"]
                            == selected_right_content
                        ),
                        None,
                    )

                    if not right_pair:
                        continue

                    used_right_contents.add(selected_right_content)

                    matching_records.append(
                        {
                            "left_pair_id": left_pair_id,
                            "selected_right_pair_id": (
                                right_pair["pair_id"]
                            ),
                        }
                    )

                    if left_pair_id == right_pair["pair_id"]:
                        correct_pairs += 1

                total_pairs = len(pairs)

                awarded_score = (
                    question_points
                    * correct_pairs
                    / total_pairs
                )

                is_correct = correct_pairs == total_pairs

                if is_correct:
                    correct_questions += 1

                matching_summary = (
                    f"{correct_pairs}/{total_pairs} cặp đúng"
                )

            # =================================
            # 4. LƯU CÂU TRẢ LỜI
            # =================================

            answer_result = db.session.execute(
                text(
                    """
                    INSERT INTO student_answers (
                        attempt_id,
                        question_id,
                        selected_option_id,
                        answer_content,
                        is_correct,
                        score,
                        grading_status,
                        answered_at,
                        graded_at
                    )
                    VALUES (
                        :attempt_id,
                        :question_id,
                        :selected_option_id,
                        :answer_content,
                        :is_correct,
                        :score,
                        :grading_status,
                        NOW(),
                        NOW()
                    )
                    """
                ),
                {
                    "attempt_id": attempt_id,
                    "question_id": question_id,
                    "selected_option_id": selected_option_id,
                    "answer_content": (
                        matching_summary
                        if question_type == "MATCHING"
                        else answer_content
                    ),
                    "is_correct": int(is_correct),
                    "score": awarded_score,
                    "grading_status": grading_status,
                },
            )

            student_answer_id = answer_result.lastrowid

            # =================================
            # 5. LƯU CHI TIẾT GHÉP TỪ
            # =================================

            if question_type == "MATCHING":

                for record in matching_records:
                    db.session.execute(
                        text(
                            """
                            INSERT INTO student_matching_answers (
                                student_answer_id,
                                left_pair_id,
                                selected_right_pair_id
                            )
                            VALUES (
                                :student_answer_id,
                                :left_pair_id,
                                :selected_right_pair_id
                            )
                            """
                        ),
                        {
                            "student_answer_id": student_answer_id,
                            "left_pair_id": record["left_pair_id"],
                            "selected_right_pair_id": (
                                record["selected_right_pair_id"]
                            ),
                        },
                    )

            total_score += awarded_score

        # =====================================
        # 6. CẬP NHẬT LƯỢT LÀM
        # =====================================

        started_at = attempt["started_at"] or datetime.now()

        duration_seconds = max(
            0,
            int((datetime.now() - started_at).total_seconds()),
        )

        duration_seconds = min(duration_seconds, 86400)

        db.session.execute(
            text(
                """
                UPDATE assessment_attempts

                SET status = 'GRADED',
                    submitted_at = NOW(),
                    correct_answers = :correct_answers,
                    score = :score,
                    duration_seconds = :duration_seconds

                WHERE attempt_id = :attempt_id
                  AND user_id = :user_id
                  AND status = 'IN_PROGRESS'
                """
            ),
            {
                "correct_answers": correct_questions,
                "score": total_score,
                "duration_seconds": duration_seconds,
                "attempt_id": attempt_id,
                "user_id": current_user.user_id,
            },
        )

        db.session.commit()

        flash("Đã nộp bài và chấm điểm thành công.", "success")

        return redirect(
            url_for(
                "learner.practice_result",
                attempt_id=attempt_id,
            )
        )

    except ValueError as exc:
        db.session.rollback()
        flash(str(exc), "warning")

        return redirect(
            url_for(
                "learner.practice_attempt",
                attempt_id=attempt_id,
            )
        )

    except SQLAlchemyError:
        db.session.rollback()

        current_app.logger.exception(
            "Lỗi lưu bài luyện tập, attempt_id=%s",
            attempt_id,
        )

        flash(
            "Không thể lưu bài làm. Vui lòng thử lại.",
            "danger",
        )

        return redirect(
            url_for(
                "learner.practice_attempt",
                attempt_id=attempt_id,
            )
        )

@learner_bp.get("/practice/attempt/<int:attempt_id>/result")
@learner_required
def practice_result(attempt_id):
    """
    UC06.7: Hiển thị kết quả và đáp án bài luyện tập.
    """

    attempt = get_owned_practice_attempt(attempt_id)

    if not attempt:
        abort(404)

    if attempt["status"] == "IN_PROGRESS":
        return redirect(
            url_for(
                "learner.practice_attempt",
                attempt_id=attempt_id,
            )
        )

    try:
        question_rows = db.session.execute(
            text(
                """
                SELECT
                    q.question_id,
                    q.question_content,
                    q.explanation,
                    q.points,
                    q.display_order,

                    sa.student_answer_id,
                    sa.selected_option_id,
                    sa.answer_content,
                    sa.is_correct,
                    sa.score,
                    sa.grading_status

                FROM questions q

                LEFT JOIN student_answers sa
                  ON sa.question_id = q.question_id
                 AND sa.attempt_id = :attempt_id

                WHERE q.assessment_id = :assessment_id

                ORDER BY q.display_order ASC, q.question_id ASC
                """
            ),
            {
                "attempt_id": attempt_id,
                "assessment_id": attempt["assessment_id"],
            },
        ).mappings().all()

        result_questions = []

        for row in question_rows:
            question = dict(row)

            question_type = attempt["question_type"]

            # =================================
            # TRẮC NGHIỆM
            # =================================

            if question_type == "MULTIPLE_CHOICE":

                options = db.session.execute(
                    text(
                        """
                        SELECT
                            option_id,
                            option_content,
                            is_correct,
                            display_order

                        FROM question_options

                        WHERE question_id = :question_id

                        ORDER BY display_order ASC
                        """
                    ),
                    {"question_id": question["question_id"]},
                ).mappings().all()

                question["options"] = [
                    dict(option) for option in options
                ]

                question["expected_answers"] = []
                question["matching_pairs"] = []

            # =================================
            # ĐIỀN TỪ
            # =================================

            elif question_type == "FILL_IN_BLANK":

                expected_answers = db.session.execute(
                    text(
                        """
                        SELECT
                            answer_content,
                            is_primary

                        FROM question_expected_answers

                        WHERE question_id = :question_id

                        ORDER BY is_primary DESC, expected_answer_id ASC
                        """
                    ),
                    {"question_id": question["question_id"]},
                ).mappings().all()

                question["expected_answers"] = [
                    dict(answer) for answer in expected_answers
                ]

                question["options"] = []
                question["matching_pairs"] = []

            # =================================
            # GHÉP TỪ
            # =================================

            elif question_type == "MATCHING":

                matching_rows = db.session.execute(
                    text(
                        """
                        SELECT
                            qmp.pair_id,
                            qmp.left_content,
                            qmp.right_content,

                            sma.selected_right_pair_id,
                            selected_pair.right_content
                                AS selected_right_content

                        FROM question_matching_pairs qmp

                        LEFT JOIN student_matching_answers sma
                          ON sma.left_pair_id = qmp.pair_id
                         AND sma.student_answer_id = :student_answer_id

                        LEFT JOIN question_matching_pairs selected_pair
                          ON selected_pair.pair_id =
                             sma.selected_right_pair_id

                        WHERE qmp.question_id = :question_id

                        ORDER BY qmp.display_order ASC
                        """
                    ),
                    {
                        "student_answer_id": question["student_answer_id"],
                        "question_id": question["question_id"],
                    },
                ).mappings().all()

                question["matching_pairs"] = [
                    dict(pair) for pair in matching_rows
                ]

                question["options"] = []
                question["expected_answers"] = []

            result_questions.append(question)

        score = float(attempt["score"] or 0)
        total_points = float(attempt["total_points"] or 0)

        percentage = (
            round(score * 100 / total_points, 2)
            if total_points > 0
            else 0
        )

        return render_template(
            "learner/practice/result.html",
            attempt=dict(attempt),
            questions=result_questions,
            percentage=percentage,
        )

    except SQLAlchemyError:
        db.session.rollback()

        current_app.logger.exception(
            "Không thể tải kết quả UC06, attempt_id=%s",
            attempt_id,
        )

        flash(
            "Không thể tải kết quả luyện tập.",
            "danger",
        )

        return redirect(url_for("learner.practice_index"))

@learner_bp.get("/practice/history")
@learner_required
def practice_history():
    """
    UC06.8: Xem lịch sử các lần luyện tập của Learner hiện tại.
    """

    try:
        history = db.session.execute(
            text(
                """
                SELECT
                    aa.attempt_id,
                    aa.attempt_number,
                    aa.total_questions,
                    aa.correct_answers,
                    aa.score,
                    aa.total_points,
                    aa.status,
                    aa.started_at,
                    aa.submitted_at,
                    aa.duration_seconds,

                    a.assessment_name,
                    a.question_type,
                    a.source_type,
                    a.source_set_id

                FROM assessment_attempts aa

                JOIN assessments a
                  ON a.assessment_id = aa.assessment_id

                WHERE aa.user_id = :user_id
                  AND a.assessment_type = 'PRACTICE'

                ORDER BY aa.started_at DESC

                LIMIT 100
                """
            ),
            {"user_id": current_user.user_id},
        ).mappings().all()

        return render_template(
            "learner/practice/history.html",
            history=[dict(row) for row in history],
        )

    except SQLAlchemyError:
        db.session.rollback()

        current_app.logger.exception(
            "Không thể tải lịch sử luyện tập UC06."
        )

        flash(
            "Không thể tải lịch sử luyện tập.",
            "danger",
        )

        return redirect(url_for("learner.practice_index"))

