# Tạo, xem và quản lý bộ Flashcard
# Quản lý bộ Flashcard trong khóa học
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

from .blueprint import lecturer_bp
from .common import lecturer_required, get_course
from app.flashcard_uploads import (
    save_flashcard_image,
    delete_flashcard_image,
)


@lecturer_bp.post("/lessons/<int:lesson_id>/attach-set")
@lecturer_required
def attach_vocabulary_set(lesson_id):
    row = db.session.execute(
        text(
            """
            SELECT le.lesson_id, le.course_id, c.language_id
            FROM lessons le
            JOIN courses c ON c.course_id = le.course_id
            WHERE le.lesson_id = :lesson_id
            LIMIT 1
            """
        ),
        {"lesson_id": lesson_id},
    ).mappings().first()

    if not row:
        abort(404)

    course = get_course(row["course_id"], require_edit=True)
    try:
        set_id = int(request.form.get("set_id", ""))
    except ValueError:
        flash("Vui lòng chọn bộ Flashcard.", "danger")
        return redirect(url_for("lecturer.course_lessons", course_id=row["course_id"]))

    allowed = db.session.execute(
        text(
            """
            SELECT COUNT(*)
            FROM vocabulary_sets
            WHERE set_id=:set_id
              AND language_id=:language_id
              AND set_type='LECTURER'
              AND status='ACTIVE'
              AND (
                    owner_user_id=:user_id
                    OR created_by_user_id=:user_id
              )
            """
        ),
        {
            "set_id": set_id,
            "language_id": course["language_id"],
            "user_id": current_user.user_id,
        },
    ).scalar()

    if not allowed:
        flash("Bộ Flashcard không hợp lệ hoặc bạn không có quyền sử dụng.", "danger")
        return redirect(url_for("lecturer.course_lessons", course_id=row["course_id"]))

    next_order = db.session.execute(
        text(
            """
            SELECT COALESCE(MAX(display_order), 0) + 1
            FROM lesson_vocabulary_sets
            WHERE lesson_id=:lesson_id
            """
        ),
        {"lesson_id": lesson_id},
    ).scalar()

    try:
        db.session.execute(
            text(
                """
                INSERT INTO lesson_vocabulary_sets
                    (lesson_id, set_id, display_order)
                VALUES (:lesson_id, :set_id, :display_order)
                """
            ),
            {"lesson_id": lesson_id, "set_id": set_id, "display_order": next_order},
        )
        db.session.commit()
        flash("Đã thêm bộ Flashcard vào bài học.", "success")
    except Exception:
        db.session.rollback()
        flash("Bộ Flashcard này có thể đã được thêm vào bài học.", "warning")

    return redirect(url_for("lecturer.course_lessons", course_id=row["course_id"]))



@lecturer_bp.post(
    "/lessons/<int:lesson_id>/flashcard-sets/<int:set_id>/remove"
)
@lecturer_required
def detach_vocabulary_set(lesson_id, set_id):

    # 1. Kiểm tra bài học tồn tại và lấy khóa học sở hữu
    lesson = db.session.execute(
        text("""
            SELECT lesson_id, course_id
            FROM lessons
            WHERE lesson_id = :lesson_id
            LIMIT 1
        """),
        {"lesson_id": lesson_id}
    ).mappings().first()

    if not lesson:
        abort(404)

    # 2. Kiểm tra quyền chỉnh sửa khóa học
    get_course(lesson["course_id"], require_edit=True)

    try:
        # 3. Chỉ xóa liên kết giữa bài học và bộ Flashcard
        result = db.session.execute(
            text("""
                DELETE FROM lesson_vocabulary_sets
                WHERE lesson_id = :lesson_id
                  AND set_id = :set_id
            """),
            {
                "lesson_id": lesson_id,
                "set_id": set_id
            }
        )

        if result.rowcount != 1:
            db.session.rollback()
            flash(
                "Bộ Flashcard không còn được gắn vào bài học.",
                "warning"
            )
        else:
            db.session.commit()
            flash(
                "Đã gỡ bộ Flashcard khỏi bài học.",
                "success"
            )

    except SQLAlchemyError:
        db.session.rollback()

        flash(
            "Không thể gỡ bộ Flashcard. Vui lòng thử lại.",
            "danger"
        )

    return redirect(
        url_for(
            "lecturer.course_lessons",
            course_id=lesson["course_id"]
        )
    )




# ========================================
# DANH SÁCH FLASHCARD ĐỘC LẬP
# Chỉ hiển thị bộ của giảng viên chưa được gắn vào bài học.
# ========================================
@lecturer_bp.get("/flashcard-sets")
@lecturer_required
def flashcard_sets():
    set_rows = db.session.execute(
        text("""
            SELECT
                vs.set_id,
                vs.set_name,
                vs.description,
                vs.language_id,
                vs.topic_id,
                vs.status,
                vs.created_at,
                l.language_name,
                t.topic_name,
                (
                    SELECT COUNT(*)
                    FROM vocabulary_items vi
                    WHERE vi.set_id = vs.set_id
                      AND vi.status = 'ACTIVE'
                      AND TRIM(vi.term) <> ''
                      AND TRIM(vi.meaning) <> ''
                ) AS vocabulary_count
            FROM vocabulary_sets vs
            JOIN languages l ON l.language_id = vs.language_id
            LEFT JOIN topics t
                ON t.topic_id = vs.topic_id
               AND t.language_id = vs.language_id
            WHERE vs.set_type = 'LECTURER'
              AND vs.status <> 'DELETED'
              AND (
                    vs.owner_user_id = :user_id
                    OR vs.created_by_user_id = :user_id
              )
              AND NOT EXISTS (
                    SELECT 1
                    FROM lesson_vocabulary_sets lvs
                    WHERE lvs.set_id = vs.set_id
              )
            ORDER BY vs.created_at DESC, vs.set_id DESC
        """),
        {"user_id": current_user.user_id},
    ).mappings().all()

    vocabulary_sets = [dict(row) for row in set_rows]

    return render_template(
        "lecturer/flashcard_sets.html",
        vocabulary_sets=vocabulary_sets,
    )


def _parse_flashcard_text(raw_text):
    """Đọc nội dung dán theo định dạng: Từ<TAB>Nghĩa<TAB>Ví dụ (tùy chọn)."""
    parsed_items = []

    for line_number, raw_line in enumerate((raw_text or "").splitlines(), start=1):
        if not raw_line.strip():
            continue

        columns = [value.strip() for value in raw_line.split("\t")]
        if len(columns) not in (2, 3):
            raise ValueError(
                f"Dòng {line_number} không hợp lệ. Cần 2 hoặc 3 cột: "
                "Từ vựng, Nghĩa, Ví dụ."
            )

        term = columns[0]
        meaning = columns[1]
        example = columns[2] if len(columns) == 3 else None

        if not term or not meaning:
            raise ValueError(
                f"Dòng {line_number} phải có cả từ vựng và nghĩa."
            )
        if len(term) > 255:
            raise ValueError(
                f"Từ vựng ở dòng {line_number} vượt quá 255 ký tự."
            )

        parsed_items.append({
            "term": term,
            "meaning": meaning,
            "example": example,
        })

    if not parsed_items:
        raise ValueError("Vui lòng nhập ít nhất một từ vựng.")

    return parsed_items


# ========================================
# TẠO BỘ FLASHCARD ĐỘC LẬP / TRONG BÀI HỌC
# ========================================
@lecturer_bp.route("/flashcard-sets/create", methods=["GET", "POST"])
@lecturer_required
def create_vocabulary_set():
    """
    Tạo bộ Flashcard độc lập hoặc thuộc một bài học.

    Dùng chung Flashcard Editor với Learner:
    - terms[]
    - meanings[]
    - examples[]
    - images[]
    """

    lesson_id = request.values.get("lesson_id", type=int)
    lesson = None
    course = None

    # ========================================
    # 1. KIỂM TRA BÀI HỌC VÀ QUYỀN TRUY CẬP
    # ========================================

    if lesson_id:
        lesson_row = db.session.execute(
            text("""
                SELECT lesson_id, course_id, lesson_name
                FROM lessons
                WHERE lesson_id = :lesson_id
                LIMIT 1
            """),
            {"lesson_id": lesson_id},
        ).mappings().first()

        if not lesson_row:
            abort(404)

        lesson = dict(lesson_row)
        course = get_course(
            lesson["course_id"],
            require_edit=True
        )

    # ========================================
    # 2. LẤY DANH SÁCH NGÔN NGỮ VÀ CHỦ ĐỀ
    # ========================================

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
            SELECT topic_id, language_id, topic_name
            FROM topics
            WHERE status = 'ACTIVE'
            ORDER BY topic_name
        """)
    ).mappings().all()

    form_data = {
        "set_name": "",
        "description": "",
        "language_id": course["language_id"] if course else "",
        "topic_id": course["topic_id"] if course else "",
    }

    def render_form():
        return render_template(
            "lecturer/flashcard_set_form.html",
            languages=[dict(row) for row in languages],
            topics=[dict(row) for row in topics],
            form_data=form_data,
            lesson=lesson,
            course=course,
        )

    if request.method == "GET":
        return render_form()

    # ========================================
    # 3. NHẬN THÔNG TIN BỘ FLASHCARD
    # ========================================

    form_data["set_name"] = request.form.get(
        "set_name", ""
    ).strip()

    form_data["description"] = request.form.get(
        "description", ""
    ).strip()

    if not course:
        form_data["language_id"] = request.form.get(
            "language_id", ""
        )

        form_data["topic_id"] = request.form.get(
            "topic_id", ""
        )

    if not form_data["set_name"]:
        flash("Vui lòng nhập tên bộ Flashcard.", "danger")
        return render_form()

    if len(form_data["set_name"]) > 200:
        flash(
            "Tên bộ Flashcard không được vượt quá 200 ký tự.",
            "danger",
        )
        return render_form()

    # ========================================
    # 4. NHẬN DANH SÁCH FLASHCARD
    # ========================================

    terms = request.form.getlist("terms[]")
    meanings = request.form.getlist("meanings[]")
    examples = request.form.getlist("examples[]")

    uploaded_images = request.files.getlist("images[]")

    if not terms:
        flash("Vui lòng thêm ít nhất một Flashcard.", "danger")
        return render_form()

    max_items = current_app.config.get(
        "MAX_FLASHCARD_ITEMS_PER_REQUEST",
        100,
    )

    if len(terms) > max_items:
        flash(
            f"Mỗi lần chỉ được tạo tối đa {max_items} Flashcard.",
            "danger",
        )
        return render_form()

    if len(terms) != len(meanings) or len(terms) != len(examples):
        flash(
            "Dữ liệu Flashcard không đồng nhất. Vui lòng thử lại.",
            "danger",
        )
        return render_form()

    # Bổ sung phần tử ảnh rỗng nếu không có file tương ứng.
    if len(uploaded_images) < len(terms):
        uploaded_images.extend(
            [None] * (len(terms) - len(uploaded_images))
        )

    if len(uploaded_images) > len(terms):
        flash("Số lượng ảnh không khớp số lượng Flashcard.", "danger")
        return render_form()

    vocabulary_items = []

    for index, (term, meaning, example) in enumerate(
        zip(terms, meanings, examples),
        start=1,
    ):
        term = (term or "").strip()
        meaning = (meaning or "").strip()
        example = (example or "").strip() or None

        if not term:
            flash(
                f"Flashcard thứ {index}: vui lòng nhập thuật ngữ.",
                "danger",
            )
            return render_form()

        if not meaning:
            flash(
                f"Flashcard thứ {index}: vui lòng nhập định nghĩa.",
                "danger",
            )
            return render_form()

        if len(term) > 255:
            flash(
                f"Flashcard thứ {index}: thuật ngữ vượt quá 255 ký tự.",
                "danger",
            )
            return render_form()

        vocabulary_items.append({
            "term": term,
            "meaning": meaning,
            "example": example,
            "image": uploaded_images[index - 1],
        })

    # ========================================
    # 5. XÁC ĐỊNH NGÔN NGỮ VÀ CHỦ ĐỀ
    # ========================================

    if course:
        language_id = course["language_id"]
        topic_id = course["topic_id"]

    else:
        try:
            language_id = int(form_data["language_id"])
        except (TypeError, ValueError):
            flash("Vui lòng chọn ngôn ngữ hợp lệ.", "danger")
            return render_form()

        try:
            topic_id = (
                int(form_data["topic_id"])
                if form_data["topic_id"]
                else None
            )
        except (TypeError, ValueError):
            flash("Chủ đề không hợp lệ.", "danger")
            return render_form()

    language_exists = db.session.execute(
        text("""
            SELECT COUNT(*)
            FROM languages
            WHERE language_id = :language_id
              AND status = 'ACTIVE'
        """),
        {"language_id": language_id},
    ).scalar()

    if not language_exists:
        flash("Ngôn ngữ không tồn tại hoặc đã ngừng hoạt động.", "danger")
        return render_form()

    if topic_id:
        topic_exists = db.session.execute(
            text("""
                SELECT COUNT(*)
                FROM topics
                WHERE topic_id = :topic_id
                  AND language_id = :language_id
                  AND status = 'ACTIVE'
            """),
            {
                "topic_id": topic_id,
                "language_id": language_id,
            },
        ).scalar()

        if not topic_exists:
            flash(
                "Chủ đề không hợp lệ hoặc không thuộc ngôn ngữ đã chọn.",
                "danger",
            )
            return render_form()

    # ========================================
    # 6. LƯU BỘ FLASHCARD, TỪ VỰNG VÀ ẢNH
    # ========================================

    saved_images = []

    def cleanup_saved_images():
        for filename in saved_images:
            delete_flashcard_image(filename)
        saved_images.clear()

    try:
        result = db.session.execute(
            text("""
                INSERT INTO vocabulary_sets (
                    set_name,
                    description,
                    set_type,
                    language_id,
                    topic_id,
                    owner_user_id,
                    created_by_user_id,
                    status
                )
                VALUES (
                    :set_name,
                    :description,
                    'LECTURER',
                    :language_id,
                    :topic_id,
                    :user_id,
                    :user_id,
                    'ACTIVE'
                )
            """),
            {
                "set_name": form_data["set_name"],
                "description": form_data["description"] or None,
                "language_id": language_id,
                "topic_id": topic_id,
                "user_id": current_user.user_id,
            },
        )

        new_set_id = result.lastrowid

        for index, item in enumerate(vocabulary_items, start=1):

            # Lưu ảnh nếu người dùng chọn ảnh.
            filename = save_flashcard_image(item["image"])

            image_url = None

            if filename:
                saved_images.append(filename)

                image_url = url_for(
                    "static",
                    filename=f"uploads/flashcards/{filename}",
                )

            db.session.execute(
                text("""
                    INSERT INTO vocabulary_items (
                        set_id,
                        term,
                        meaning,
                        example,
                        image_url,
                        display_order,
                        status
                    )
                    VALUES (
                        :set_id,
                        :term,
                        :meaning,
                        :example,
                        :image_url,
                        :display_order,
                        'ACTIVE'
                    )
                """),
                {
                    "set_id": new_set_id,
                    "term": item["term"],
                    "meaning": item["meaning"],
                    "example": item["example"],
                    "image_url": image_url,
                    "display_order": index,
                },
            )

        # Nếu tạo từ chi tiết bài học, tự động liên kết.
        if lesson:
            next_order = db.session.execute(
                text("""
                    SELECT COALESCE(MAX(display_order), 0) + 1
                    FROM lesson_vocabulary_sets
                    WHERE lesson_id = :lesson_id
                """),
                {"lesson_id": lesson_id},
            ).scalar()

            db.session.execute(
                text("""
                    INSERT INTO lesson_vocabulary_sets (
                        lesson_id,
                        set_id,
                        display_order
                    )
                    VALUES (
                        :lesson_id,
                        :set_id,
                        :display_order
                    )
                """),
                {
                    "lesson_id": lesson_id,
                    "set_id": new_set_id,
                    "display_order": next_order,
                },
            )

        db.session.commit()

        # Chỉ giữ ảnh sau khi Database đã commit thành công.
        saved_images.clear()

        flash(
            f"Đã tạo bộ Flashcard với "
            f"{len(vocabulary_items)} thẻ.",
            "success",
        )

        if lesson:
            return redirect(url_for(
                "lecturer.view_flashcard_set",
                set_id=new_set_id,
                from_lesson_id=lesson_id,
            ))

        return redirect(url_for("lecturer.flashcard_sets"))

    except ValueError as exc:
        db.session.rollback()
        cleanup_saved_images()

        flash(str(exc), "danger")
        return render_form()

    except SQLAlchemyError:
        db.session.rollback()
        cleanup_saved_images()

        current_app.logger.exception(
            "Không thể tạo bộ Flashcard cho Lecturer."
        )

        flash(
            "Không thể lưu bộ Flashcard. Vui lòng kiểm tra Terminal.",
            "danger",
        )
        return render_form()

    except Exception:
        db.session.rollback()
        cleanup_saved_images()

        current_app.logger.exception(
            "Lỗi không xác định khi tạo bộ Flashcard cho Lecturer."
        )

        flash(
            "Đã xảy ra lỗi khi tạo bộ Flashcard.",
            "danger",
        )
        return render_form()



@lecturer_bp.get("/flashcard-sets/<int:set_id>")
@lecturer_required
def view_flashcard_set(set_id):

# ========================================
# 1. KIỂM TRA QUYỀN XEM BỘ FLASHCARD
# ========================================

    set_row = db.session.execute(
        text("""
            SELECT
                vs.set_id,
                vs.set_name,
                vs.description,
                vs.set_type,
                vs.language_id,
                vs.topic_id,
                vs.owner_user_id,
                vs.created_by_user_id,
                vs.status,
                vs.created_at,

                l.language_name,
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
                ) AS active_items,

                (
                    SELECT COUNT(DISTINCT lvs.lesson_id)
                    FROM lesson_vocabulary_sets lvs
                    WHERE lvs.set_id = vs.set_id
                ) AS linked_lessons_count

            FROM vocabulary_sets vs

            JOIN languages l
                ON l.language_id = vs.language_id

            LEFT JOIN topics t
                ON t.topic_id = vs.topic_id
               AND t.language_id = vs.language_id

            WHERE vs.set_id = :set_id

              AND (
                    vs.set_type = 'COMMON'
                    OR vs.owner_user_id = :user_id
                    OR vs.created_by_user_id = :user_id
              )

            LIMIT 1
        """),
        {
            "set_id": set_id,
            "user_id": current_user.user_id
        }
    ).mappings().first()

    # Không tồn tại hoặc không được phép xem
    if not set_row:
        abort(404)

    flashcard_set = dict(set_row)

# ========================================
# 2. XÁC ĐỊNH QUYỀN CHỈNH SỬA
# ========================================

    can_edit = (
        flashcard_set["set_type"] != "COMMON"
        and (
            flashcard_set["owner_user_id"] == current_user.user_id
            or flashcard_set["created_by_user_id"] == current_user.user_id
        )
    )

    # Mặc định quay lại trang quản lý các bộ Flashcard độc lập.
    back_url = url_for("lecturer.flashcard_sets")
    back_label = "Quản lý bộ Flashcard"

    # Nếu người dùng mở từ chi tiết bài học, chỉ dùng đường dẫn quay lại
    # khi bộ Flashcard thực sự được liên kết với bài học đó.
    from_lesson_id = request.args.get("from_lesson_id", type=int)

    if from_lesson_id:
        linked_lesson = db.session.execute(
            text("""
                SELECT le.lesson_id, le.course_id
                FROM lesson_vocabulary_sets lvs
                JOIN lessons le ON le.lesson_id = lvs.lesson_id
                WHERE lvs.lesson_id = :lesson_id
                  AND lvs.set_id = :set_id
                LIMIT 1
            """),
            {"lesson_id": from_lesson_id, "set_id": set_id},
        ).mappings().first()

        if linked_lesson:
            # get_course xác thực người dùng có quyền truy cập khóa học.
            get_course(linked_lesson["course_id"])
            back_url = url_for(
                "lecturer.view_lesson",
                lesson_id=from_lesson_id,
            )
            back_label = "Quay lại bài học"

# ========================================
# 3. LẤY DANH SÁCH TỪ VỰNG
# ========================================

    item_rows = db.session.execute(
        text("""
            SELECT
                item_id,
                set_id,
                term,
                meaning,
                example,
                image_url,
                display_order,
                status

            FROM vocabulary_items

            WHERE set_id = :set_id

            ORDER BY display_order ASC, item_id ASC
        """),
        {"set_id": set_id}
    ).mappings().all()

    items = [
        dict(row)
        for row in item_rows
    ]

    # Chỉ đưa Flashcard hợp lệ và đang hoạt động vào chế độ học.
    study_items = [
        {
            "item_id": item["item_id"],
            "term": item["term"],
            "meaning": item["meaning"],
            "example": item["example"],
            "image_url": item["image_url"],
            "display_order": item["display_order"],
        }
        for item in items
        if (
            item["status"] == "ACTIVE"
            and item["term"]
            and item["term"].strip()
            and item["meaning"]
            and item["meaning"].strip()
        )
    ]

# ========================================
# 4. TRẢ DỮ LIỆU CHO GIAO DIỆN
# ========================================

    return render_template(
        "lecturer/flashcard_set_detail.html",
        flashcard_set=flashcard_set,
        items=items,
        study_items=study_items,
        can_edit=can_edit,
        back_url=back_url,
        back_label=back_label,
    )

@lecturer_bp.post(
    "/courses/<int:course_id>/lessons/<int:lesson_id>/flashcard-sets/create"
)
@lecturer_required
def create_and_attach_vocabulary_set(course_id, lesson_id):

    # ========================================
    # 1. KIỂM TRA QUYỀN KHÓA HỌC
    # ========================================

    course = get_course(course_id, require_edit=True)

    # Kiểm tra bài học có thuộc khóa học này không
    lesson_exists = db.session.execute(
        text("""
            SELECT COUNT(*)
            FROM lessons
            WHERE lesson_id = :lesson_id
              AND course_id = :course_id
        """),
        {
            "lesson_id": lesson_id,
            "course_id": course_id
        }
    ).scalar()

    if not lesson_exists:
        abort(404)

    # ========================================
    # 2. LẤY THÔNG TIN BỘ FLASHCARD
    # ========================================

    set_name = request.form.get("set_name", "").strip()

    description = (
        request.form.get("description", "").strip() or None
    )

    vocabulary_text = request.form.get(
        "vocabulary_entries", ""
    )

    if not set_name:
        flash("Vui lòng nhập tên bộ Flashcard.", "danger")
        return redirect(url_for(
            "lecturer.course_lessons",
            course_id=course_id
        ))

    if len(set_name) > 200:
        flash("Tên bộ Flashcard không được vượt quá 200 ký tự.", "danger")
        return redirect(url_for(
            "lecturer.course_lessons",
            course_id=course_id
        ))

    # ========================================
    # 3. PHÂN TÍCH DANH SÁCH TỪ VỰNG
    # ========================================

    vocabulary_items = []

    for line_number, raw_line in enumerate(
        vocabulary_text.splitlines(), start=1
    ):

        if not raw_line.strip():
            continue

        # Mỗi dòng gồm:
        # Từ vựng [TAB] Nghĩa [TAB] Ví dụ (không bắt buộc)

        columns = [
            value.strip()
            for value in raw_line.split("\t")
        ]

        if len(columns) not in (2, 3):
            flash(
                f"Dòng {line_number} không hợp lệ. "
                "Mỗi dòng cần có 2 hoặc 3 cột: "
                "Từ vựng, Nghĩa, Ví dụ.",
                "danger"
            )
            return redirect(url_for(
                "lecturer.course_lessons",
                course_id=course_id
            ))

        term = columns[0]
        meaning = columns[1]
        example = columns[2] if len(columns) == 3 else None

        if not term or not meaning:
            flash(
                f"Dòng {line_number} phải có cả từ vựng và nghĩa.",
                "danger"
            )
            return redirect(url_for(
                "lecturer.course_lessons",
                course_id=course_id
            ))

        if len(term) > 255:
            flash(
                f"Từ vựng ở dòng {line_number} vượt quá 255 ký tự.",
                "danger"
            )
            return redirect(url_for(
                "lecturer.course_lessons",
                course_id=course_id
            ))

        vocabulary_items.append({
            "term": term,
            "meaning": meaning,
            "example": example
        })

    if not vocabulary_items:
        flash("Vui lòng nhập ít nhất một từ vựng.", "danger")
        return redirect(url_for(
            "lecturer.course_lessons",
            course_id=course_id
        ))

    # ========================================
    # 4. TẠO BỘ FLASHCARD VÀ THÊM TỪ VỰNG
    # ========================================

    try:

        # Tạo bộ Flashcard thuộc quyền sở hữu giảng viên
        result = db.session.execute(
            text("""
                INSERT INTO vocabulary_sets (
                    set_name,
                    description,
                    set_type,
                    language_id,
                    topic_id,
                    owner_user_id,
                    created_by_user_id,
                    status
                )
                VALUES (
                    :set_name,
                    :description,
                    'LECTURER',
                    :language_id,
                    :topic_id,
                    :user_id,
                    :user_id,
                    'ACTIVE'
                )
            """),
            {
                "set_name": set_name,
                "description": description,
                "language_id": course["language_id"],
                "topic_id": course["topic_id"],
                "user_id": current_user.user_id
            }
        )

        new_set_id = result.lastrowid

        # Thêm từng từ vựng vào bộ vừa tạo
        for index, item in enumerate(vocabulary_items, start=1):

            db.session.execute(
                text("""
                    INSERT INTO vocabulary_items (
                        set_id,
                        term,
                        meaning,
                        example,
                        display_order,
                        status
                    )
                    VALUES (
                        :set_id,
                        :term,
                        :meaning,
                        :example,
                        :display_order,
                        'ACTIVE'
                    )
                """),
                {
                    "set_id": new_set_id,
                    "term": item["term"],
                    "meaning": item["meaning"],
                    "example": item["example"],
                    "display_order": index
                }
            )

        # ========================================
        # 5. GẮN BỘ FLASHCARD VÀO BÀI HỌC
        # ========================================

        next_order = db.session.execute(
            text("""
                SELECT COALESCE(MAX(display_order), 0) + 1
                FROM lesson_vocabulary_sets
                WHERE lesson_id = :lesson_id
            """),
            {"lesson_id": lesson_id}
        ).scalar()

        db.session.execute(
            text("""
                INSERT INTO lesson_vocabulary_sets (
                    lesson_id,
                    set_id,
                    display_order
                )
                VALUES (
                    :lesson_id,
                    :set_id,
                    :display_order
                )
            """),
            {
                "lesson_id": lesson_id,
                "set_id": new_set_id,
                "display_order": next_order
            }
        )

        # ========================================
        # 6. LƯU GIAO DỊCH
        # ========================================

        db.session.commit()

        flash(
            f"Đã tạo bộ Flashcard và thêm "
            f"{len(vocabulary_items)} từ vựng vào bài học.",
            "success"
        )

    except SQLAlchemyError:

        # Ghi lại lỗi SQL chi tiết vào Terminal
        current_app.logger.exception(
            "Loi khi tao va gan bo Flashcard"
        )

        # Hoàn tác toàn bộ giao dịch
        db.session.rollback()

        flash(
            "Không thể tạo bộ Flashcard. "
            "Vui lòng kiểm tra lỗi trong Terminal.",
            "danger"
        )

    return redirect(url_for(
        "lecturer.view_lesson",
        lesson_id=lesson_id
    ))
