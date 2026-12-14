"""Các hàm truy vấn và kiểm tra quyền dùng chung cho Learner."""

from flask_login import current_user
from sqlalchemy import text

from app.extensions import db


VALID_MEMORY_STATUSES = {
    "NOT_REMEMBERED",
    "LEARNING",
    "REMEMBERED",
}

def get_current_learning_language_id(user_id: str):
    """
    Lấy ID ngôn ngữ hiện tại của người học.

    Chỉ trả về ngôn ngữ đang được chọn và còn hoạt động.
    Nếu chưa chọn ngôn ngữ hợp lệ thì trả về None.
    """

    return db.session.execute(
        text(
            """
            SELECT ull.language_id
            FROM user_learning_languages AS ull
            JOIN languages AS l
              ON l.language_id = ull.language_id
            WHERE ull.user_id = :user_id
              AND ull.is_current = 1
              AND l.status = 'ACTIVE'
            LIMIT 1
            """
        ),
        {"user_id": user_id},
    ).scalar()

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

            /* Chỉ cho phép học bộ Flashcard thuộc ngôn ngữ hiện tại */
            AND EXISTS (
                SELECT 1
                FROM user_learning_languages AS ull
                JOIN languages AS current_language
                    ON current_language.language_id = ull.language_id
                WHERE ull.user_id = :user_id
                    AND ull.language_id = vs.language_id
                    AND ull.is_current = 1
                    AND current_language.status = 'ACTIVE'
            )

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

def get_accessible_sets(language_id: int, search_text: str = ""):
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
              AND vs.language_id = :language_id
              -- Chỉ hiển thị bộ từ chung và bộ từ của giảng viên
              AND vs.set_type IN ('COMMON', 'LECTURER')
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
            "language_id": language_id,
            "keyword": search_text,
            "like_keyword": f"%{search_text}%",
        },
    ).mappings().all()

def get_published_courses(
    search_text="",
    limit=None,
    language_id=None,
    topic_id=None,
    enrollment_filter=""
):
    """Lấy khóa học đã xuất bản và trạng thái đăng ký của Learner."""

    query = """
        SELECT course_data.*
        FROM (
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
                    SELECT COUNT(DISTINCT lvs.set_id)
                    FROM lesson_vocabulary_sets lvs
                    JOIN lessons le
                      ON le.lesson_id = lvs.lesson_id
                    WHERE le.course_id = c.course_id
                      AND le.status = 'PUBLISHED'
                ) AS flashcard_set_count,

                (
                    SELECT COUNT(DISTINCT vi.item_id)
                    FROM lesson_vocabulary_sets lvs
                    JOIN lessons le
                      ON le.lesson_id = lvs.lesson_id
                    JOIN vocabulary_items vi
                      ON vi.set_id = lvs.set_id
                     AND vi.status = 'ACTIVE'
                    WHERE le.course_id = c.course_id
                      AND le.status = 'PUBLISHED'
                ) AS card_count,

                (
                    SELECT COUNT(*)
                    FROM enrollments e2
                    WHERE e2.course_id = c.course_id
                      AND e2.status = 'APPROVED'
                ) AS learner_count,

                COALESCE(
                    (
                        SELECT e.status
                        FROM enrollments e
                        WHERE e.course_id = c.course_id
                          AND e.learner_user_id = :user_id
                        ORDER BY e.enrollment_id DESC
                        LIMIT 1
                    ),
                    'AVAILABLE'
                ) AS enrollment_status

            FROM courses c

            JOIN languages l
              ON l.language_id = c.language_id

            LEFT JOIN topics t
              ON t.topic_id = c.topic_id
             AND t.language_id = c.language_id

            JOIN users u
              ON u.user_id = c.created_by_user_id

            WHERE c.status = 'PUBLISHED'
              AND l.status = 'ACTIVE'

              AND (
                    :keyword = ''
                    OR c.course_name LIKE :like_keyword
                    OR COALESCE(c.description, '') LIKE :like_keyword
                    OR l.language_name LIKE :like_keyword
                    OR COALESCE(t.topic_name, '') LIKE :like_keyword
                    OR u.full_name LIKE :like_keyword
              )

              AND (
                    :language_id IS NULL
                    OR c.language_id = :language_id
              )

              AND (
                    :topic_id IS NULL
                    OR c.topic_id = :topic_id
              )

        ) AS course_data

        WHERE (
            :enrollment_filter = ''

            OR (
                :enrollment_filter = 'AVAILABLE'
                AND course_data.enrollment_status
                    IN ('AVAILABLE', 'REJECTED', 'CANCELLED')
            )

            OR course_data.enrollment_status = :enrollment_filter
        )

        ORDER BY course_data.created_at DESC,
                 course_data.course_id DESC
    """

    params = {
        "user_id": current_user.user_id,
        "keyword": search_text,
        "like_keyword": f"%{search_text}%",
        "language_id": language_id,
        "topic_id": topic_id,
        "enrollment_filter": enrollment_filter,
    }

    if limit is not None:
        query += " LIMIT :limit"
        params["limit"] = int(limit)

    return db.session.execute(
        text(query),
        params
    ).mappings().all()

def get_owned_personal_vocabulary_set(
    set_id: int,
    user_id,
    language_id: int
):
    """Chỉ lấy bộ PERSONAL thuộc người học và ngôn ngữ hiện tại."""

    return db.session.execute(
        text(
            """
            SELECT
                vs.set_id,
                vs.set_name,
                vs.description,
                vs.set_type,
                vs.language_id,
                vs.owner_user_id,
                vs.created_at,
                vs.updated_at,
                l.language_name

            FROM vocabulary_sets AS vs

            JOIN languages AS l
              ON l.language_id = vs.language_id

            WHERE vs.set_id = :set_id
              AND vs.set_type = 'PERSONAL'
              AND vs.owner_user_id = :user_id
              AND vs.language_id = :language_id
              AND vs.status = 'ACTIVE'
              AND l.status = 'ACTIVE'

            LIMIT 1
            """
        ),
        {
            "set_id": set_id,
            "user_id": user_id,
            "language_id": language_id,
        },
    ).mappings().first()
