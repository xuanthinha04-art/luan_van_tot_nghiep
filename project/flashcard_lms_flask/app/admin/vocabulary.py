
# =========================================
# KHAI BÁO THƯ VIỆN
# =========================================

from math import ceil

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
from sqlalchemy.exc import IntegrityError, SQLAlchemyError

from app.extensions import db
from .blueprint import admin_bp
from .common import admin_required


# Số bản ghi hiển thị trên mỗi trang.
PER_PAGE = 10

# =========================================
# NHÓM 1. CÁC HÀM DÙNG CHUNG
# =========================================

def parse_positive_id(value):
    """Chuyển giá trị thành ID nguyên dương."""
    try:
        value = int(value)
        return value if value > 0 else None
    except (TypeError, ValueError):
        return None


def get_common_set(set_id):
    """Lấy thông tin một bộ từ và chỉ chấp nhận nguồn COMMON."""
    return db.session.execute(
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
                vs.updated_at,
                l.language_name,
                l.language_code,
                l.status AS language_status,
                t.topic_name,
                t.status AS topic_status
            FROM vocabulary_sets AS vs
            JOIN languages AS l
                ON l.language_id = vs.language_id
            LEFT JOIN topics AS t
                ON t.topic_id = vs.topic_id
               AND t.language_id = vs.language_id
            WHERE vs.set_id = :set_id
              AND vs.set_type = 'COMMON'
            LIMIT 1
        """),
        {"set_id": set_id},
    ).mappings().first()


def get_common_item(item_id):
    """Lấy một mục từ, đồng thời xác nhận bộ chứa nó là COMMON."""
    return db.session.execute(
        text("""
            SELECT
                vi.item_id,
                vi.set_id,
                vi.term,
                vi.meaning,
                vi.example,
                vi.image_url,
                vi.display_order,
                vi.status,
                vi.created_at,
                vi.updated_at,
                vs.set_name,
                vs.language_id,
                vs.topic_id,
                vs.status AS set_status,
                l.language_name,
                l.status AS language_status,
                t.status AS topic_status
            FROM vocabulary_items AS vi
            JOIN vocabulary_sets AS vs
                ON vs.set_id = vi.set_id
            JOIN languages AS l
                ON l.language_id = vs.language_id
            LEFT JOIN topics AS t
                ON t.topic_id = vs.topic_id
               AND t.language_id = vs.language_id
            WHERE vi.item_id = :item_id
              AND vs.set_type = 'COMMON'
            LIMIT 1
        """),
        {"item_id": item_id},
    ).mappings().first()


def get_active_languages():
    """Lấy các ngôn ngữ đang hoạt động."""
    rows = db.session.execute(
        text("""
            SELECT
                language_id,
                language_name,
                language_code
            FROM languages
            WHERE status = 'ACTIVE'
            ORDER BY language_name
        """)
    ).mappings().all()

    return [dict(row) for row in rows]


def get_active_topics():
    """Lấy chủ đề đang hoạt động thuộc ngôn ngữ đang hoạt động."""
    rows = db.session.execute(
        text("""
            SELECT
                t.topic_id,
                t.topic_name,
                t.language_id
            FROM topics AS t
            JOIN languages AS l
                ON l.language_id = t.language_id
            WHERE t.status = 'ACTIVE'
              AND l.status = 'ACTIVE'
            ORDER BY l.language_name, t.topic_name
        """)
    ).mappings().all()

    return [dict(row) for row in rows]


def get_active_common_sets():
    """Lấy bộ COMMON có thể sử dụng để thêm mục từ."""
    rows = db.session.execute(
        text("""
            SELECT
                vs.set_id,
                vs.set_name,
                vs.language_id,
                vs.topic_id,
                l.language_name,
                t.topic_name
            FROM vocabulary_sets AS vs
            JOIN languages AS l
                ON l.language_id = vs.language_id
            LEFT JOIN topics AS t
                ON t.topic_id = vs.topic_id
               AND t.language_id = vs.language_id
            WHERE vs.set_type = 'COMMON'
              AND vs.status = 'ACTIVE'
              AND l.status = 'ACTIVE'
              AND (
                    vs.topic_id IS NULL
                    OR t.status = 'ACTIVE'
              )
            ORDER BY l.language_name, t.topic_name, vs.set_name
        """)
    ).mappings().all()

    return [dict(row) for row in rows]


def get_all_common_sets():
    """Lấy tất cả bộ COMMON để sử dụng làm bộ lọc."""
    rows = db.session.execute(
        text("""
            SELECT
                vs.set_id,
                vs.set_name,
                vs.status,
                vs.language_id
            FROM vocabulary_sets AS vs
            WHERE vs.set_type = 'COMMON'
            ORDER BY vs.set_name
        """)
    ).mappings().all()

    return [dict(row) for row in rows]


def validate_set_form():
    """Kiểm tra dữ liệu biểu mẫu bộ từ."""
    set_name = " ".join(
        request.form.get("set_name", "").split()
    )
    description = request.form.get(
        "description", ""
    ).strip()

    if not set_name:
        return None, "Vui lòng nhập tên bộ từ."

    if len(set_name) > 200:
        return None, "Tên bộ từ không được vượt quá 200 ký tự."

    return {
        "set_name": set_name,
        "description": description or None,
    }, None


def validate_item_form():
    """Kiểm tra dữ liệu biểu mẫu mục từ."""
    term = request.form.get("term", "").strip()
    meaning = request.form.get("meaning", "").strip()
    example = request.form.get("example", "").strip()
    image_url = request.form.get("image_url", "").strip()

    if not term:
        return None, "Vui lòng nhập từ hoặc cụm từ."

    if len(term) > 255:
        return None, "Từ vựng không được vượt quá 255 ký tự."

    if not meaning:
        return None, "Vui lòng nhập nghĩa của từ."

    if len(image_url) > 500:
        return None, "Đường dẫn hình ảnh không được vượt quá 500 ký tự."

    return {
        "term": term,
        "meaning": meaning,
        "example": example or None,
        "image_url": image_url or None,
    }, None


def item_duplicate_exists(
    set_id,
    term,
    meaning,
    exclude_item_id=None
):
    """
    Kiểm tra trùng trong cùng bộ:
    Cùng từ và cùng nghĩa mới được xem là trùng.
    Cùng từ nhưng khác nghĩa vẫn được phép.
    """
    sql = """
        SELECT item_id
        FROM vocabulary_items
        WHERE set_id = :set_id
          AND LOWER(TRIM(term)) = LOWER(:term)
          AND LOWER(TRIM(meaning)) = LOWER(:meaning)
    """

    params = {
        "set_id": set_id,
        "term": term,
        "meaning": meaning,
    }

    if exclude_item_id is not None:
        sql += " AND item_id <> :item_id"
        params["item_id"] = exclude_item_id

    sql += " LIMIT 1"

    result = db.session.execute(
        text(sql),
        params,
    ).scalar()

    return result is not None

# =========================================
# NHÓM 2. QUẢN LÝ BỘ TỪ VỰNG CHUNG
# =========================================

@admin_bp.get("/vocabulary/sets")
@admin_required
def vocabulary_sets():
    keyword = request.args.get("q", "").strip()[:100]
    status_filter = request.args.get(
        "status", ""
    ).strip().upper()
    language_filter = parse_positive_id(
        request.args.get("language_id")
    )

    if status_filter not in {"ACTIVE", "INACTIVE"}:
        status_filter = ""

    page = parse_positive_id(request.args.get("page")) or 1

    try:
        # Thống kê tổng bộ từ COMMON.
        stats_row = db.session.execute(
            text("""
                SELECT
                    COUNT(*) AS total_sets,
                    COALESCE(SUM(status = 'ACTIVE'), 0) AS active_sets,
                    COALESCE(SUM(status = 'INACTIVE'), 0) AS inactive_sets
                FROM vocabulary_sets
                WHERE set_type = 'COMMON'
            """)
        ).mappings().first()

        stats = dict(stats_row)

        # Điều kiện tìm kiếm và lọc.
        conditions = ["vs.set_type = 'COMMON'"]
        params = {}

        if keyword:
            conditions.append("""
                (
                    vs.set_name LIKE :keyword
                    OR vs.description LIKE :keyword
                    OR l.language_name LIKE :keyword
                    OR l.language_code LIKE :keyword
                    OR t.topic_name LIKE :keyword
                )
            """)
            params["keyword"] = f"%{keyword}%"

        if status_filter:
            conditions.append("vs.status = :status")
            params["status"] = status_filter

        if language_filter:
            conditions.append("vs.language_id = :language_id")
            params["language_id"] = language_filter

        where_sql = "WHERE " + " AND ".join(conditions)

        # Đếm số bộ từ sau khi lọc.
        total_filtered = db.session.execute(
            text(f"""
                SELECT COUNT(*)
                FROM vocabulary_sets AS vs
                JOIN languages AS l
                    ON l.language_id = vs.language_id
                LEFT JOIN topics AS t
                    ON t.topic_id = vs.topic_id
                   AND t.language_id = vs.language_id
                {where_sql}
            """),
            params,
        ).scalar() or 0

        total_pages = max(ceil(total_filtered / PER_PAGE), 1)
        page = min(page, total_pages)
        offset = (page - 1) * PER_PAGE

        # Lấy danh sách bộ từ và số mục từ bên trong.
        rows = db.session.execute(
            text(f"""
                SELECT
                    vs.set_id,
                    vs.set_name,
                    vs.description,
                    vs.language_id,
                    vs.topic_id,
                    vs.status,
                    vs.created_at,
                    l.language_name,
                    l.language_code,
                    t.topic_name,
                    (
                        SELECT COUNT(*)
                        FROM vocabulary_items AS vi
                        WHERE vi.set_id = vs.set_id
                    ) AS total_items,
                    (
                        SELECT COUNT(*)
                        FROM vocabulary_items AS vi
                        WHERE vi.set_id = vs.set_id
                          AND vi.status = 'ACTIVE'
                    ) AS active_items
                FROM vocabulary_sets AS vs
                JOIN languages AS l
                    ON l.language_id = vs.language_id
                LEFT JOIN topics AS t
                    ON t.topic_id = vs.topic_id
                   AND t.language_id = vs.language_id
                {where_sql}
                ORDER BY vs.created_at DESC, vs.set_id DESC
                LIMIT :limit OFFSET :offset
            """),
            {
                **params,
                "limit": PER_PAGE,
                "offset": offset,
            },
        ).mappings().all()

        start_number = offset + 1 if total_filtered else 0
        end_number = min(offset + PER_PAGE, total_filtered)

    except SQLAlchemyError:
        db.session.rollback()
        current_app.logger.exception(
            "Lỗi khi tải danh sách bộ từ COMMON"
        )
        flash("Không thể tải danh sách bộ từ vựng.", "danger")
        return redirect(url_for("admin.dashboard"))

    return render_template(
        "admin/vocabulary_sets.html",
        sets=[dict(row) for row in rows],
        languages=get_active_languages(),
        stats=stats,
        keyword=keyword,
        status_filter=status_filter,
        language_filter=language_filter,
        page=page,
        total_pages=total_pages,
        total_filtered=total_filtered,
        start_number=start_number,
        end_number=end_number,
    )

# =========================================
# 2. TẠO BỘ TỪ CHUNG
# =========================================

@admin_bp.route(
    "/vocabulary/sets/create",
    methods=["GET", "POST"]
)
@admin_required
def create_vocabulary_set():
    languages = get_active_languages()
    topics = get_active_topics()

    if request.method == "GET":
        return render_template(
            "admin/vocabulary_set_form.html",
            vocabulary_set=None,
            languages=languages,
            topics=topics,
            form_title="Tạo bộ từ vựng chung",
        )

    data, error = validate_set_form()

    if error:
        flash(error, "danger")
        return redirect(url_for("admin.create_vocabulary_set"))

    language_id = parse_positive_id(
        request.form.get("language_id")
    )
    topic_raw = request.form.get("topic_id", "").strip()
    topic_id = parse_positive_id(topic_raw) if topic_raw else None

    if not language_id or (topic_raw and not topic_id):
        flash("Vui lòng chọn ngôn ngữ và chủ đề hợp lệ.", "danger")
        return redirect(url_for("admin.create_vocabulary_set"))

    try:
        # Kiểm tra ngôn ngữ còn hoạt động.
        language = db.session.execute(
            text("""
                SELECT language_id
                FROM languages
                WHERE language_id = :language_id
                  AND status = 'ACTIVE'
                LIMIT 1
            """),
            {"language_id": language_id},
        ).scalar()

        if not language:
            flash(
                "Ngôn ngữ không tồn tại hoặc đã ngừng hoạt động.",
                "danger",
            )
            return redirect(url_for("admin.create_vocabulary_set"))

        # Nếu có chọn chủ đề, phải thuộc đúng ngôn ngữ.
        if topic_id is not None:
            topic = db.session.execute(
                text("""
                    SELECT topic_id
                    FROM topics
                    WHERE topic_id = :topic_id
                      AND language_id = :language_id
                      AND status = 'ACTIVE'
                    LIMIT 1
                """),
                {
                    "topic_id": topic_id,
                    "language_id": language_id,
                },
            ).scalar()

            if not topic:
                flash(
                    "Chủ đề không hợp lệ hoặc không thuộc ngôn ngữ đã chọn.",
                    "danger",
                )
                return redirect(url_for("admin.create_vocabulary_set"))

        # Tạo bộ từ thuộc nguồn COMMON.
        db.session.execute(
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
                    'COMMON',
                    :language_id,
                    :topic_id,
                    NULL,
                    :created_by_user_id,
                    'ACTIVE'
                )
            """),
            {
                **data,
                "language_id": language_id,
                "topic_id": topic_id,
                "created_by_user_id": current_user.user_id,
            },
        )

        db.session.commit()
        flash("Tạo bộ từ vựng chung thành công.", "success")
        return redirect(url_for("admin.vocabulary_sets"))

    except IntegrityError:
        db.session.rollback()
        flash("Dữ liệu bộ từ không hợp lệ hoặc liên kết không tồn tại.", "danger")

    except SQLAlchemyError:
        db.session.rollback()
        current_app.logger.exception("Lỗi khi tạo bộ từ COMMON")
        flash("Không thể tạo bộ từ vựng chung.", "danger")

    return redirect(url_for("admin.create_vocabulary_set"))

# =========================================
# 3. CHỈNH SỬA BỘ TỪ CHUNG
# =========================================

@admin_bp.route(
    "/vocabulary/sets/<int:set_id>/edit",
    methods=["GET", "POST"]
)
@admin_required
def edit_vocabulary_set(set_id):
    vocabulary_set = get_common_set(set_id)

    if not vocabulary_set:
        abort(404)

    if request.method == "GET":
        return render_template(
            "admin/vocabulary_set_form.html",
            vocabulary_set=dict(vocabulary_set),
            languages=[],
            topics=[],
            form_title="Chỉnh sửa bộ từ vựng chung",
        )

    data, error = validate_set_form()

    if error:
        flash(error, "danger")
        return redirect(
            url_for("admin.edit_vocabulary_set", set_id=set_id)
        )

    try:
        db.session.execute(
            text("""
                UPDATE vocabulary_sets
                SET
                    set_name = :set_name,
                    description = :description,
                    updated_at = CURRENT_TIMESTAMP
                WHERE set_id = :set_id
                  AND set_type = 'COMMON'
            """),
            {
                **data,
                "set_id": set_id,
            },
        )

        db.session.commit()
        flash("Cập nhật bộ từ vựng thành công.", "success")
        return redirect(url_for("admin.vocabulary_sets"))

    except SQLAlchemyError:
        db.session.rollback()
        current_app.logger.exception(
            "Lỗi cập nhật bộ từ COMMON %s", set_id
        )
        flash("Không thể cập nhật bộ từ vựng.", "danger")

    return redirect(
        url_for("admin.edit_vocabulary_set", set_id=set_id)
    )

# =========================================
# 4. KÍCH HOẠT / NGỪNG CUNG CẤP BỘ TỪ
# =========================================

@admin_bp.post(
    "/vocabulary/sets/<int:set_id>/toggle-status"
)
@admin_required
def toggle_vocabulary_set_status(set_id):
    try:
        vocabulary_set = get_common_set(set_id)

        if not vocabulary_set:
            abort(404)

        if vocabulary_set["status"] == "ACTIVE":
            new_status = "INACTIVE"
            message = (
                f"Đã ngừng cung cấp bộ từ "
                f"{vocabulary_set['set_name']}."
            )
            category = "danger"

        elif vocabulary_set["status"] == "INACTIVE":
            # Không kích hoạt bộ từ nếu ngôn ngữ đã ngừng hoạt động.
            if vocabulary_set["language_status"] != "ACTIVE":
                flash(
                    "Không thể kích hoạt vì ngôn ngữ đã ngừng hoạt động.",
                    "warning",
                )
                return redirect(url_for("admin.vocabulary_sets"))

            # Nếu bộ từ gắn với chủ đề, chủ đề cũng phải hoạt động.
            if (
                vocabulary_set["topic_id"] is not None
                and vocabulary_set["topic_status"] != "ACTIVE"
            ):
                flash(
                    "Không thể kích hoạt vì chủ đề đã ngừng hoạt động.",
                    "warning",
                )
                return redirect(url_for("admin.vocabulary_sets"))

            new_status = "ACTIVE"
            message = (
                f"Đã kích hoạt bộ từ "
                f"{vocabulary_set['set_name']}."
            )
            category = "success"

        else:
            flash("Trạng thái bộ từ không hợp lệ.", "warning")
            return redirect(url_for("admin.vocabulary_sets"))

        db.session.execute(
            text("""
                UPDATE vocabulary_sets
                SET
                    status = :status,
                    updated_at = CURRENT_TIMESTAMP
                WHERE set_id = :set_id
                  AND set_type = 'COMMON'
            """),
            {
                "status": new_status,
                "set_id": set_id,
            },
        )

        db.session.commit()
        flash(message, category)

    except SQLAlchemyError:
        db.session.rollback()
        current_app.logger.exception(
            "Lỗi thay đổi trạng thái bộ từ %s", set_id
        )
        flash("Không thể thay đổi trạng thái bộ từ.", "danger")

    return redirect(url_for("admin.vocabulary_sets"))

# =========================================
# NHÓM 3. QUẢN LÝ TỪ VỰNG CHUNG
# =========================================

@admin_bp.get("/vocabulary")
@admin_required
def vocabulary():
    keyword = request.args.get("q", "").strip()[:100]
    status_filter = request.args.get(
        "status", ""
    ).strip().upper()

    if status_filter not in {"ACTIVE", "INACTIVE"}:
        status_filter = ""

    language_filter = parse_positive_id(
        request.args.get("language_id")
    )
    topic_filter = parse_positive_id(
        request.args.get("topic_id")
    )
    set_filter = parse_positive_id(
        request.args.get("set_id")
    )
    page = parse_positive_id(request.args.get("page")) or 1

    try:
        # Thống kê các mục từ thuộc bộ COMMON.
        stats_row = db.session.execute(
            text("""
                SELECT
                    COUNT(*) AS total_items,
                    COALESCE(SUM(vi.status = 'ACTIVE'), 0) AS active_items,
                    COALESCE(SUM(vi.status = 'INACTIVE'), 0) AS inactive_items
                FROM vocabulary_items AS vi
                JOIN vocabulary_sets AS vs
                    ON vs.set_id = vi.set_id
                WHERE vs.set_type = 'COMMON'
            """)
        ).mappings().first()

        stats = dict(stats_row)

        # Điều kiện lọc.
        conditions = ["vs.set_type = 'COMMON'"]
        params = {}

        if keyword:
            conditions.append("""
                (
                    vi.term LIKE :keyword
                    OR vi.meaning LIKE :keyword
                    OR vi.example LIKE :keyword
                    OR vs.set_name LIKE :keyword
                    OR l.language_name LIKE :keyword
                    OR t.topic_name LIKE :keyword
                )
            """)
            params["keyword"] = f"%{keyword}%"

        if status_filter:
            conditions.append("vi.status = :status")
            params["status"] = status_filter

        if language_filter:
            conditions.append("vs.language_id = :language_id")
            params["language_id"] = language_filter

        if topic_filter:
            conditions.append("vs.topic_id = :topic_id")
            params["topic_id"] = topic_filter

        if set_filter:
            conditions.append("vs.set_id = :set_id")
            params["set_id"] = set_filter

        where_sql = "WHERE " + " AND ".join(conditions)

        # Đếm kết quả.
        total_filtered = db.session.execute(
            text(f"""
                SELECT COUNT(*)
                FROM vocabulary_items AS vi
                JOIN vocabulary_sets AS vs
                    ON vs.set_id = vi.set_id
                JOIN languages AS l
                    ON l.language_id = vs.language_id
                LEFT JOIN topics AS t
                    ON t.topic_id = vs.topic_id
                   AND t.language_id = vs.language_id
                {where_sql}
            """),
            params,
        ).scalar() or 0

        total_pages = max(ceil(total_filtered / PER_PAGE), 1)
        page = min(page, total_pages)
        offset = (page - 1) * PER_PAGE

        # Lấy danh sách mục từ.
        rows = db.session.execute(
            text(f"""
                SELECT
                    vi.item_id,
                    vi.term,
                    vi.meaning,
                    vi.example,
                    vi.image_url,
                    vi.display_order,
                    vi.status,
                    vi.created_at,
                    vs.set_id,
                    vs.set_name,
                    vs.status AS set_status,
                    vs.language_id,
                    vs.topic_id,
                    l.language_name,
                    l.language_code,
                    t.topic_name
                FROM vocabulary_items AS vi
                JOIN vocabulary_sets AS vs
                    ON vs.set_id = vi.set_id
                JOIN languages AS l
                    ON l.language_id = vs.language_id
                LEFT JOIN topics AS t
                    ON t.topic_id = vs.topic_id
                   AND t.language_id = vs.language_id
                {where_sql}
                ORDER BY vi.created_at DESC, vi.item_id DESC
                LIMIT :limit OFFSET :offset
            """),
            {
                **params,
                "limit": PER_PAGE,
                "offset": offset,
            },
        ).mappings().all()

        start_number = offset + 1 if total_filtered else 0
        end_number = min(offset + PER_PAGE, total_filtered)

    except SQLAlchemyError:
        db.session.rollback()
        current_app.logger.exception(
            "Lỗi khi tải danh sách mục từ COMMON"
        )
        flash("Không thể tải danh sách từ vựng.", "danger")
        return redirect(url_for("admin.vocabulary_sets"))

    return render_template(
        "admin/vocabulary.html",
        items=[dict(row) for row in rows],
        sets=get_all_common_sets(),
        languages=get_active_languages(),
        topics=get_active_topics(),
        stats=stats,
        keyword=keyword,
        status_filter=status_filter,
        language_filter=language_filter,
        topic_filter=topic_filter,
        set_filter=set_filter,
        page=page,
        total_pages=total_pages,
        total_filtered=total_filtered,
        start_number=start_number,
        end_number=end_number,
    )

# =========================================
# 6. THÊM MỤC TỪ COMMON
# =========================================

@admin_bp.route(
    "/vocabulary/create",
    methods=["GET", "POST"]
)
@admin_required
def create_vocabulary_item():
    common_sets = get_active_common_sets()

    if request.method == "GET":
        return render_template(
            "admin/vocabulary_form.html",
            item=None,
            common_sets=common_sets,
            form_title="Thêm từ vựng chung",
        )

    if not common_sets:
        flash(
            "Chưa có bộ từ chung đang hoạt động. Hãy tạo bộ từ trước.",
            "warning",
        )
        return redirect(url_for("admin.vocabulary_sets"))

    data, error = validate_item_form()

    if error:
        flash(error, "danger")
        return redirect(url_for("admin.create_vocabulary_item"))

    set_id = parse_positive_id(request.form.get("set_id"))

    if not set_id:
        flash("Vui lòng chọn bộ từ vựng hợp lệ.", "danger")
        return redirect(url_for("admin.create_vocabulary_item"))

    try:
        vocabulary_set = get_common_set(set_id)

        # Chỉ thêm từ vào bộ COMMON còn hoạt động
        # và có ngôn ngữ/chủ đề hợp lệ.
        if not vocabulary_set:
            flash("Không tìm thấy bộ từ vựng chung.", "danger")
            return redirect(url_for("admin.create_vocabulary_item"))

        if (
            vocabulary_set["status"] != "ACTIVE"
            or vocabulary_set["language_status"] != "ACTIVE"
            or (
                vocabulary_set["topic_id"] is not None
                and vocabulary_set["topic_status"] != "ACTIVE"
            )
        ):
            flash(
                "Bộ từ, ngôn ngữ hoặc chủ đề đã ngừng hoạt động.",
                "danger",
            )
            return redirect(url_for("admin.create_vocabulary_item"))

        # Không cho thêm bản ghi trùng cả từ và nghĩa trong cùng bộ.
        if item_duplicate_exists(
            set_id,
            data["term"],
            data["meaning"],
        ):
            flash(
                "Từ và nghĩa này đã tồn tại trong bộ từ đã chọn.",
                "danger",
            )
            return redirect(url_for("admin.create_vocabulary_item"))

        # Tự động xác định thứ tự tiếp theo.
        next_order = db.session.execute(
            text("""
                SELECT COALESCE(MAX(display_order), 0) + 1
                FROM vocabulary_items
                WHERE set_id = :set_id
            """),
            {"set_id": set_id},
        ).scalar()

        # Lưu mục từ mới.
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
                **data,
                "set_id": set_id,
                "display_order": next_order,
            },
        )

        db.session.commit()
        flash("Thêm từ vựng thành công.", "success")
        return redirect(
            url_for("admin.vocabulary", set_id=set_id)
        )

    except IntegrityError:
        db.session.rollback()
        flash(
            "Không thể thêm từ do dữ liệu bị trùng hoặc không hợp lệ.",
            "danger",
        )

    except SQLAlchemyError:
        db.session.rollback()
        current_app.logger.exception(
            "Lỗi khi thêm mục từ vào bộ COMMON %s", set_id
        )
        flash("Không thể thêm từ vựng. Vui lòng thử lại.", "danger")

    return redirect(url_for("admin.create_vocabulary_item"))

# =========================================
# 7. CHỈNH SỬA MỤC TỪ COMMON
# =========================================

@admin_bp.route(
    "/vocabulary/<int:item_id>/edit",
    methods=["GET", "POST"]
)
@admin_required
def edit_vocabulary_item(item_id):
    item = get_common_item(item_id)

    if not item:
        abort(404)

    if request.method == "GET":
        return render_template(
            "admin/vocabulary_form.html",
            item=dict(item),
            common_sets=[],
            form_title="Chỉnh sửa từ vựng",
        )

    data, error = validate_item_form()

    if error:
        flash(error, "danger")
        return redirect(
            url_for("admin.edit_vocabulary_item", item_id=item_id)
        )

    try:
        set_id = item["set_id"]

        # Kiểm tra trùng, loại trừ chính mục từ đang sửa.
        if item_duplicate_exists(
            set_id,
            data["term"],
            data["meaning"],
            exclude_item_id=item_id,
        ):
            flash(
                "Từ và nghĩa này đã tồn tại trong bộ từ.",
                "danger",
            )
            return redirect(
                url_for("admin.edit_vocabulary_item", item_id=item_id)
            )

        db.session.execute(
            text("""
                UPDATE vocabulary_items
                SET
                    term = :term,
                    meaning = :meaning,
                    example = :example,
                    image_url = :image_url,
                    updated_at = CURRENT_TIMESTAMP
                WHERE item_id = :item_id
                  AND set_id = :set_id
            """),
            {
                **data,
                "item_id": item_id,
                "set_id": set_id,
            },
        )

        db.session.commit()
        flash("Cập nhật từ vựng thành công.", "success")
        return redirect(
            url_for("admin.vocabulary", set_id=set_id)
        )

    except SQLAlchemyError:
        db.session.rollback()
        current_app.logger.exception(
            "Lỗi cập nhật mục từ COMMON %s", item_id
        )
        flash("Không thể cập nhật từ vựng.", "danger")

    return redirect(
        url_for("admin.edit_vocabulary_item", item_id=item_id)
    )

# =========================================
# 8. KÍCH HOẠT / NGỪNG CUNG CẤP MỤC TỪ
# =========================================

@admin_bp.post(
    "/vocabulary/<int:item_id>/toggle-status"
)
@admin_required
def toggle_vocabulary_item_status(item_id):
    try:
        item = get_common_item(item_id)

        if not item:
            abort(404)

        if item["status"] == "ACTIVE":
            new_status = "INACTIVE"
            message = f"Đã ngừng cung cấp từ {item['term']}."
            category = "danger"

        elif item["status"] == "INACTIVE":
            # Khi kích hoạt lại, kiểm tra các dữ liệu cha.
            if item["set_status"] != "ACTIVE":
                flash(
                    "Không thể kích hoạt vì bộ từ đã ngừng hoạt động.",
                    "warning",
                )
                return redirect(
                    url_for("admin.vocabulary", set_id=item["set_id"])
                )

            if item["language_status"] != "ACTIVE":
                flash(
                    "Không thể kích hoạt vì ngôn ngữ đã ngừng hoạt động.",
                    "warning",
                )
                return redirect(
                    url_for("admin.vocabulary", set_id=item["set_id"])
                )

            if (
                item["topic_id"] is not None
                and item["topic_status"] != "ACTIVE"
            ):
                flash(
                    "Không thể kích hoạt vì chủ đề đã ngừng hoạt động.",
                    "warning",
                )
                return redirect(
                    url_for("admin.vocabulary", set_id=item["set_id"])
                )

            new_status = "ACTIVE"
            message = f"Đã kích hoạt lại từ {item['term']}."
            category = "success"

        else:
            flash("Trạng thái từ vựng không hợp lệ.", "warning")
            return redirect(url_for("admin.vocabulary"))

        db.session.execute(
            text("""
                UPDATE vocabulary_items
                SET
                    status = :status,
                    updated_at = CURRENT_TIMESTAMP
                WHERE item_id = :item_id
            """),
            {
                "status": new_status,
                "item_id": item_id,
            },
        )

        db.session.commit()
        flash(message, category)

    except SQLAlchemyError:
        db.session.rollback()
        current_app.logger.exception(
            "Lỗi thay đổi trạng thái mục từ %s", item_id
        )
        flash("Không thể thay đổi trạng thái từ vựng.", "danger")

    return redirect(url_for("admin.vocabulary"))
