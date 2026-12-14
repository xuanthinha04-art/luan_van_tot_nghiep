"""Quản lý thư viện bộ từ vựng cá nhân của Người học."""

from flask import abort, current_app, flash, redirect, render_template, request, url_for
from flask_login import current_user
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from app.extensions import db
from app.flashcard_uploads import (
    save_flashcard_image,
    delete_flashcard_image,
)

from .blueprint import learner_bp
from .common import learner_required
from .helpers import (
    get_current_learning_language_id,
    get_owned_personal_vocabulary_set,
)


@learner_bp.get("/personal-vocabulary-sets")
@learner_required
def personal_vocabulary_sets():
    """Hiển thị các bộ từ cá nhân của người học."""

    user_id = current_user.user_id

    try:
        # Lấy ngôn ngữ hiện tại của người học.
        language_id = get_current_learning_language_id(user_id)

        # Chưa chọn ngôn ngữ thì chuyển đến UC03.
        if language_id is None:
            flash(
                "Vui lòng chọn ngôn ngữ học tập trước khi mở Thư viện.",
                "info"
            )
            return redirect(
                url_for("learner.learning_languages")
            )

        # Lấy tên ngôn ngữ hiện tại.
        current_language = db.session.execute(
            text(
                """
                SELECT language_id, language_name
                FROM languages
                WHERE language_id = :language_id
                  AND status = 'ACTIVE'
                LIMIT 1
                """
            ),
            {"language_id": language_id},
        ).mappings().first()

        if not current_language:
            flash(
                "Ngôn ngữ học tập hiện tại không còn khả dụng.",
                "warning"
            )
            return redirect(
                url_for("learner.learning_languages")
            )

        # Lấy từ khóa tìm kiếm.
        keyword = request.args.get("q", "").strip()[:100]

        # Chỉ lấy các bộ PERSONAL do người học hiện tại sở hữu
        # và thuộc ngôn ngữ hiện tại.
        rows = db.session.execute(
            text(
                """
                SELECT
                    vs.set_id,
                    vs.set_name,
                    vs.description,
                    vs.language_id,
                    vs.topic_id,
                    vs.created_at,
                    vs.updated_at,
                    l.language_name,
                    t.topic_name,

                    COUNT(
                        CASE
                            WHEN vi.status = 'ACTIVE'
                             AND TRIM(vi.term) <> ''
                             AND TRIM(vi.meaning) <> ''
                            THEN vi.item_id
                        END
                    ) AS item_count

                FROM vocabulary_sets AS vs

                JOIN languages AS l
                  ON l.language_id = vs.language_id

                LEFT JOIN topics AS t
                  ON t.topic_id = vs.topic_id
                 AND t.language_id = vs.language_id

                LEFT JOIN vocabulary_items AS vi
                  ON vi.set_id = vs.set_id

                WHERE vs.set_type = 'PERSONAL'
                  AND vs.owner_user_id = :user_id
                  AND vs.language_id = :language_id
                  AND vs.status = 'ACTIVE'
                  AND l.status = 'ACTIVE'

                  AND (
                        :keyword = ''
                        OR vs.set_name LIKE :like_keyword
                        OR COALESCE(vs.description, '') LIKE :like_keyword
                        OR COALESCE(t.topic_name, '') LIKE :like_keyword
                  )

                GROUP BY
                    vs.set_id,
                    vs.set_name,
                    vs.description,
                    vs.language_id,
                    vs.topic_id,
                    vs.created_at,
                    vs.updated_at,
                    l.language_name,
                    t.topic_name

                ORDER BY
                    COALESCE(vs.updated_at, vs.created_at) DESC,
                    vs.set_id DESC
                """
            ),
            {
                "user_id": user_id,
                "language_id": language_id,
                "keyword": keyword,
                "like_keyword": f"%{keyword}%",
            },
        ).mappings().all()

        personal_sets = [dict(row) for row in rows]

    except SQLAlchemyError:
        db.session.rollback()

        current_app.logger.exception(
            "Không thể tải thư viện từ vựng cá nhân của Learner %s",
            user_id
        )

        flash(
            "Không thể tải Thư viện. Vui lòng thử lại.",
            "danger"
        )

        return redirect(
            url_for("learner.dashboard")
        )

    return render_template(
        "learner/personal_vocabulary_sets.html",
        personal_sets=personal_sets,
        current_language=dict(current_language),
        keyword=keyword,
    )


@learner_bp.route(
    "/personal-vocabulary-sets/create",
    methods=["GET", "POST"]
)
@learner_required
def create_personal_vocabulary_set():
    """Tạo một bộ từ vựng cá nhân thuộc ngôn ngữ hiện tại."""

    user_id = current_user.user_id

    try:
        # Lấy ngôn ngữ hiện tại của người học.
        language_id = get_current_learning_language_id(user_id)

        if language_id is None:
            flash(
                "Vui lòng chọn ngôn ngữ học tập trước khi tạo bộ từ.",
                "warning"
            )
            return redirect(
                url_for("learner.learning_languages")
            )

        # Lấy thông tin ngôn ngữ hiện tại.
        current_language = db.session.execute(
            text(
                """
                SELECT language_id, language_name
                FROM languages
                WHERE language_id = :language_id
                  AND status = 'ACTIVE'
                LIMIT 1
                """
            ),
            {"language_id": language_id},
        ).mappings().first()

        if not current_language:
            flash(
                "Ngôn ngữ hiện tại không còn hoạt động.",
                "warning"
            )
            return redirect(
                url_for("learner.learning_languages")
            )

        # =====================================
        # HIỂN THỊ BIỂU MẪU
        # =====================================

        if request.method == "GET":
            return render_template(
                "learner/personal_vocabulary_set_form.html",
                current_language=dict(current_language),
                vocabulary_set=None,
            )

        # =====================================
        # LẤY VÀ KIỂM TRA DỮ LIỆU
        # =====================================

        set_name = " ".join(
            request.form.get("set_name", "").split()
        )

        description = request.form.get(
            "description", ""
        ).strip() or None

        # Kiểm tra tên bộ từ.
        if not set_name:
            flash(
                "Vui lòng nhập tên bộ từ vựng.",
                "danger"
            )

        elif len(set_name) > 150:
            flash(
                "Tên bộ từ không được vượt quá 150 ký tự.",
                "danger"
            )

        else:
            # =================================
            # LƯU BỘ TỪ VÀO DATABASE
            # =================================

            try:
                result = db.session.execute(
                    text(
                        """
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
                            'PERSONAL',
                            :language_id,
                            NULL,
                            :owner_user_id,
                            :created_by_user_id,
                            'ACTIVE'
                        )
                        """
                    ),
                    {
                        "set_name": set_name,
                        "description": description,
                        "language_id": language_id,
                        "owner_user_id": user_id,
                        "created_by_user_id": user_id,
                    },
                )

                # Lấy ID của bộ từ vừa tạo.
                new_set_id = result.lastrowid

                db.session.commit()

                flash(
                    "Tạo bộ từ thành công. Hãy bắt đầu thêm Flashcard!",
                    "success"
                )

                # Chuyển thẳng đến trang chi tiết bộ từ.
                return redirect(
                    url_for(
                        "learner.personal_vocabulary_set_detail",
                        set_id=new_set_id
                    )
                )

            except SQLAlchemyError:
                db.session.rollback()

                current_app.logger.exception(
                    "Không thể tạo bộ từ cá nhân cho Learner %s",
                    user_id
                )

                flash(
                    "Không thể tạo bộ từ. Vui lòng thử lại.",
                    "danger"
                )


    except SQLAlchemyError:
        db.session.rollback()

        current_app.logger.exception(
            "Lỗi khi tải biểu mẫu tạo bộ từ cá nhân của Learner %s",
            user_id
        )

        flash(
            "Không thể xử lý yêu cầu. Vui lòng thử lại.",
            "danger"
        )

        return redirect(
            url_for("learner.personal_vocabulary_sets")
        )

    return render_template(
        "learner/personal_vocabulary_set_form.html",
        current_language=dict(current_language),
        vocabulary_set=None,
    )


@learner_bp.get("/personal-vocabulary-sets/<int:set_id>")
@learner_required
def personal_vocabulary_set_detail(set_id):
    """Hiển thị chi tiết bộ từ và danh sách Flashcard."""

    user_id = current_user.user_id

    # Lấy ngôn ngữ hiện tại.
    language_id = get_current_learning_language_id(user_id)

    if language_id is None:
        return redirect(
            url_for("learner.learning_languages")
        )

    try:
        # Kiểm tra quyền sở hữu bộ từ.
        set_row = get_owned_personal_vocabulary_set(
            set_id,
            user_id,
            language_id
        )

        if not set_row:
            abort(404)

        # Lấy tất cả Flashcard thuộc bộ từ.
        item_rows = db.session.execute(
            text(
                """
                SELECT
                    item_id,
                    set_id,
                    term,
                    meaning,
                    example,
                    image_url,
                    display_order,
                    status,
                    created_at

                FROM vocabulary_items

                WHERE set_id = :set_id

                ORDER BY display_order ASC, item_id ASC
                """
            ),
            {"set_id": set_id},
        ).mappings().all()

        items = [dict(row) for row in item_rows]

        active_item_count = sum(
            1 for item in items
            if item["status"] == "ACTIVE"
        )

    except SQLAlchemyError:
        db.session.rollback()

        current_app.logger.exception(
            "Không thể tải chi tiết bộ từ cá nhân %s",
            set_id
        )

        flash(
            "Không thể tải nội dung bộ từ. Vui lòng thử lại.",
            "danger"
        )

        return redirect(
            url_for("learner.personal_vocabulary_sets")
        )

    return render_template(
        "learner/personal_vocabulary_set_detail.html",
        flashcard_set=dict(set_row),
        items=items,
        active_item_count=active_item_count,
    )


@learner_bp.post(
    "/personal-vocabulary-sets/<int:set_id>/items/create"
)
@learner_required
def create_personal_vocabulary_item(set_id):
    """
    Thêm nhiều Flashcard vào bộ từ cá nhân trong một lần gửi.

    Mỗi Flashcard gồm:
    - Thuật ngữ.
    - Nghĩa.
    - Ví dụ (không bắt buộc).
    - Ảnh (không bắt buộc).
    """

    user_id = current_user.user_id

    # Kiểm tra ngôn ngữ hiện tại.
    language_id = get_current_learning_language_id(user_id)

    if language_id is None:
        return redirect(
            url_for("learner.learning_languages")
        )

    # Kiểm tra quyền sở hữu bộ từ.
    try:
        set_row = get_owned_personal_vocabulary_set(
            set_id,
            user_id,
            language_id
        )

    except SQLAlchemyError:
        db.session.rollback()

        current_app.logger.exception(
            "Không thể kiểm tra quyền sở hữu bộ từ PERSONAL %s",
            set_id
        )

        flash(
            "Không thể kiểm tra bộ từ. Vui lòng thử lại.",
            "danger"
        )

        return redirect(
            url_for(
                "learner.personal_vocabulary_set_detail",
                set_id=set_id
            )
        )

    if not set_row:
        abort(404)

    # Theo dõi các ảnh đã lưu để có thể xóa nếu xảy ra lỗi.
    saved_images = []

    def cleanup_saved_images():
        """Xóa các ảnh đã tải lên nếu Database lưu thất bại."""

        for filename in saved_images:
            delete_flashcard_image(filename)

        saved_images.clear()

    try:
        # ========================================
        # 1. NHẬN DỮ LIỆU TỪ BIỂU MẪU
        # ========================================

        terms = request.form.getlist("terms[]")
        meanings = request.form.getlist("meanings[]")
        examples = request.form.getlist("examples[]")

        uploaded_images = request.files.getlist("images[]")

        # Kiểm tra số lượng Flashcard.
        max_items = current_app.config[
            "MAX_FLASHCARD_ITEMS_PER_REQUEST"
        ]

        if not terms:
            raise ValueError(
                "Vui lòng nhập ít nhất một Flashcard."
            )

        if len(terms) > max_items:
            raise ValueError(
                f"Mỗi lần chỉ được thêm tối đa {max_items} Flashcard."
            )

        # Kiểm tra số lượng trường có khớp nhau không.
        if (
            len(terms) != len(meanings)
            or len(terms) != len(examples)
        ):
            raise ValueError(
                "Dữ liệu Flashcard không đồng nhất. "
                "Vui lòng tải lại trang và thử lại."
            )

        # Nếu biểu mẫu không gửi danh sách file,
        # tạo danh sách ảnh trống tương ứng với số thẻ.
        if not uploaded_images:
            uploaded_images = [None] * len(terms)

        elif len(uploaded_images) != len(terms):
            raise ValueError(
                "Số lượng ảnh không khớp với số lượng Flashcard."
            )

        # ========================================
        # 2. KIỂM TRA NỘI DUNG CÁC FLASHCARD
        # ========================================

        flashcard_items = []

        for index, (term, meaning, example) in enumerate(
            zip(terms, meanings, examples),
            start=1
        ):
            term = (term or "").strip()
            meaning = (meaning or "").strip()
            example = (example or "").strip() or None

            # Thuật ngữ và nghĩa là hai trường bắt buộc.
            if not term:
                raise ValueError(
                    f"Flashcard thứ {index}: "
                    "Vui lòng nhập thuật ngữ."
                )

            if not meaning:
                raise ValueError(
                    f"Flashcard thứ {index}: "
                    "Vui lòng nhập nghĩa."
                )

            # Kiểm tra giới hạn cột term trong Database.
            if len(term) > 255:
                raise ValueError(
                    f"Flashcard thứ {index}: "
                    "Thuật ngữ không được vượt quá 255 ký tự."
                )

            flashcard_items.append({
                "term": term,
                "meaning": meaning,
                "example": example,
            })

        # ========================================
        # 3. KIỂM TRA DỮ LIỆU TRÙNG LẶP
        # ========================================

        existing_rows = db.session.execute(
            text(
                """
                SELECT
                    LOWER(TRIM(term)) AS term_key,
                    LOWER(TRIM(meaning)) AS meaning_key
                FROM vocabulary_items
                WHERE set_id = :set_id
                  AND status = 'ACTIVE'
                """
            ),
            {"set_id": set_id},
        ).mappings().all()

        # Tập hợp các cặp thuật ngữ và nghĩa đã tồn tại.
        existing_pairs = {
            (row["term_key"], row["meaning_key"])
            for row in existing_rows
        }

        # Kiểm tra cả dữ liệu trùng giữa các thẻ mới.
        for index, item in enumerate(flashcard_items, start=1):
            pair = (
                item["term"].strip().lower(),
                item["meaning"].strip().lower(),
            )

            if pair in existing_pairs:
                raise ValueError(
                    f"Flashcard thứ {index}: "
                    "Thuật ngữ và nghĩa này đã tồn tại "
                    "trong bộ từ."
                )

            # Thêm vào tập để phát hiện trùng trong cùng lần gửi.
            existing_pairs.add(pair)

        # ========================================
        # 4. XÁC ĐỊNH THỨ TỰ FLASHCARD
        # ========================================

        next_order = db.session.execute(
            text(
                """
                SELECT COALESCE(MAX(display_order), 0) + 1
                FROM vocabulary_items
                WHERE set_id = :set_id
                """
            ),
            {"set_id": set_id},
        ).scalar()

        # ========================================
        # 5. LƯU ẢNH VÀ THÊM FLASHCARD
        # ========================================

        for index, item in enumerate(flashcard_items):

            uploaded_file = uploaded_images[index]

            # Lưu ảnh nếu người dùng đã chọn.
            filename = save_flashcard_image(uploaded_file)

            image_url = None

            if filename:
                saved_images.append(filename)

                # Tạo đường dẫn truy cập ảnh qua Flask static.
                image_url = url_for(
                    "static",
                    filename=f"uploads/flashcards/{filename}"
                )

            # Thêm Flashcard vào Database.
            db.session.execute(
                text(
                    """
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
                    """
                ),
                {
                    "set_id": set_id,
                    "term": item["term"],
                    "meaning": item["meaning"],
                    "example": item["example"],
                    "image_url": image_url,
                    "display_order": next_order + index,
                },
            )

        # Chỉ commit sau khi tất cả Flashcard được thêm thành công.
        db.session.commit()

        flash(
            f"Đã thêm thành công {len(flashcard_items)} Flashcard.",
            "success"
        )

        # Database đã commit nên không xóa các ảnh đã lưu.
        saved_images.clear()

    except ValueError as exc:
        # Rollback Database nếu dữ liệu không hợp lệ.
        db.session.rollback()

        # Xóa những ảnh đã tải lên trước khi phát hiện lỗi.
        cleanup_saved_images()

        flash(str(exc), "danger")

    except SQLAlchemyError:
        # Rollback toàn bộ dữ liệu nếu Database xảy ra lỗi.
        db.session.rollback()

        cleanup_saved_images()

        current_app.logger.exception(
            "Không thể thêm Flashcard vào bộ từ cá nhân %s",
            set_id
        )

        flash(
            "Không thể lưu Flashcard. Vui lòng thử lại.",
            "danger"
        )

    except Exception:
        # Xử lý lỗi ngoài dự kiến và dọn các file ảnh đã lưu.
        db.session.rollback()

        cleanup_saved_images()

        current_app.logger.exception(
            "Lỗi không xác định khi thêm Flashcard vào bộ từ %s",
            set_id
        )

        flash(
            "Đã xảy ra lỗi khi thêm Flashcard. Vui lòng thử lại.",
            "danger"
        )

    # Luôn quay lại trang chi tiết của bộ từ hiện tại.
    return redirect(
        url_for(
            "learner.personal_vocabulary_set_detail",
            set_id=set_id
        )
    )
