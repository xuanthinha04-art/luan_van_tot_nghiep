import uuid
from pathlib import Path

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
# CẤU HÌNH TÀI LIỆU MINH CHỨNG
# =========================================

MAX_DOCUMENTS = 5
MAX_DOCUMENT_SIZE = 5 * 1024 * 1024

ALLOWED_EXTENSIONS = {
    ".pdf",
    ".png",
    ".jpg",
    ".jpeg",
}


# =========================================
# HÀM LƯU TÀI LIỆU MINH CHỨNG
# =========================================

def save_lecturer_document(upload, request_id):

    if not upload or not upload.filename:
        return None

    original_name = upload.filename.replace("\\", "/").split("/")[-1]

    extension = Path(original_name).suffix.lower()

    if extension not in ALLOWED_EXTENSIONS:
        raise ValueError(
            "Chỉ chấp nhận tài liệu PDF, PNG hoặc JPG."
        )

    content = upload.read(MAX_DOCUMENT_SIZE + 1)

    if not content:
        raise ValueError("Tệp tải lên không có dữ liệu.")

    if len(content) > MAX_DOCUMENT_SIZE:
        raise ValueError(
            "Mỗi tài liệu không được vượt quá 5 MB."
        )

    # Kiểm tra chữ ký thực tế của file.
    valid_file = False

    if extension == ".pdf":
        valid_file = content.startswith(b"%PDF-")

    elif extension == ".png":
        valid_file = content.startswith(
            b"\x89PNG\r\n\x1a\n"
        )

    elif extension in {".jpg", ".jpeg"}:
        valid_file = content.startswith(b"\xff\xd8\xff")

    if not valid_file:
        raise ValueError(
            "Nội dung tệp không đúng định dạng đã chọn."
        )

    stored_filename = f"{uuid.uuid4().hex}{extension}"

    upload_root = (
        Path(current_app.instance_path)
        / "uploads"
        / "lecturer_requests"
    )

    request_folder = upload_root / str(request_id)

    request_folder.mkdir(
        parents=True,
        exist_ok=True
    )

    destination = request_folder / stored_filename

    destination.write_bytes(content)

    relative_path = (
        f"lecturer_requests/{request_id}/{stored_filename}"
    )

    return {
        "file_name": original_name[:255],
        "file_url": relative_path,
        "file_type": upload.mimetype or "application/octet-stream",
        "absolute_path": destination,
    }


# =========================================
# UC01 – GỬI YÊU CẦU TRỞ THÀNH GIẢNG VIÊN
# =========================================

@learner_bp.route(
    "/lecturer-application",
    methods=["GET", "POST"]
)
@learner_required
def lecturer_application():

    user_id = current_user.user_id

    # =====================================
    # 1. KIỂM TRA YÊU CẦU ĐANG CHỜ DUYỆT
    # =====================================

    try:

        latest_request = db.session.execute(
            text("""
                SELECT
                    request_id,
                    specialization,
                    experience_years,
                    professional_info,
                    introduction,
                    status,
                    review_note,
                    submitted_at,
                    reviewed_at

                FROM lecturer_requests

                WHERE user_id = :user_id

                ORDER BY
                    submitted_at DESC,
                    request_id DESC

                LIMIT 1
            """),
            {"user_id": user_id},
        ).mappings().first()

    except SQLAlchemyError:

        db.session.rollback()

        current_app.logger.exception(
            "Không thể tải yêu cầu Giảng viên."
        )

        abort(500)

    # =====================================
    # 2. XỬ LÝ FORM GỬI YÊU CẦU
    # =====================================

    if request.method == "POST":

        specialization = request.form.get(
            "specialization", ""
        ).strip()

        experience_raw = request.form.get(
            "experience_years", ""
        ).strip()

        professional_info = request.form.get(
            "professional_info", ""
        ).strip()

        introduction = request.form.get(
            "introduction", ""
        ).strip()

        # Kiểm tra chuyên môn.
        if not specialization:

            flash(
                "Vui lòng nhập chuyên môn của bạn.",
                "danger"
            )

            return redirect(
                url_for("learner.lecturer_application")
            )

        if len(specialization) > 150:

            flash(
                "Chuyên môn không được vượt quá 150 ký tự.",
                "danger"
            )

            return redirect(
                url_for("learner.lecturer_application")
            )

        # Kiểm tra số năm kinh nghiệm.
        experience_years = None

        if experience_raw:

            try:
                experience_years = int(experience_raw)

            except ValueError:

                flash(
                    "Số năm kinh nghiệm phải là số nguyên.",
                    "danger"
                )

                return redirect(
                    url_for("learner.lecturer_application")
                )

            if not 0 <= experience_years <= 60:

                flash(
                    "Số năm kinh nghiệm phải từ 0 đến 60.",
                    "danger"
                )

                return redirect(
                    url_for("learner.lecturer_application")
                )

        # Kiểm tra tài liệu.
        documents = [
            file
            for file in request.files.getlist("documents")
            if file and file.filename
        ]

        if len(documents) > MAX_DOCUMENTS:

            flash(
                "Bạn chỉ được đính kèm tối đa 5 tài liệu.",
                "danger"
            )

            return redirect(
                url_for("learner.lecturer_application")
            )

        saved_files = []

        try:

            # Khóa bản ghi người dùng để hạn chế gửi
            # hai yêu cầu PENDING đồng thời.
            db.session.execute(
                text("""
                    SELECT user_id
                    FROM users
                    WHERE user_id = :user_id
                    FOR UPDATE
                """),
                {"user_id": user_id},
            ).first()

            # Không cho gửi yêu cầu nếu đã có yêu cầu PENDING.
            pending_request = db.session.execute(
                text("""
                    SELECT request_id
                    FROM lecturer_requests
                    WHERE user_id = :user_id
                      AND status = 'PENDING'
                    LIMIT 1
                """),
                {"user_id": user_id},
            ).first()

            if pending_request:

                db.session.rollback()

                flash(
                    "Bạn đã có yêu cầu đang chờ Admin xét duyệt.",
                    "warning"
                )

                return redirect(
                    url_for("learner.lecturer_application")
                )

            # Tạo yêu cầu mới.
            result = db.session.execute(
                text("""
                    INSERT INTO lecturer_requests (
                        user_id,
                        specialization,
                        experience_years,
                        professional_info,
                        introduction,
                        status,
                        submitted_at
                    )
                    VALUES (
                        :user_id,
                        :specialization,
                        :experience_years,
                        :professional_info,
                        :introduction,
                        'PENDING',
                        NOW()
                    )
                """),
                {
                    "user_id": user_id,
                    "specialization": specialization,
                    "experience_years": experience_years,
                    "professional_info": professional_info or None,
                    "introduction": introduction or None,
                },
            )

            request_id = result.lastrowid

            # Lưu tài liệu minh chứng.
            for upload in documents:

                saved = save_lecturer_document(
                    upload,
                    request_id
                )

                if saved:

                    saved_files.append(
                        saved["absolute_path"]
                    )

                    db.session.execute(
                        text("""
                            INSERT INTO lecturer_request_documents (
                                request_id,
                                file_name,
                                file_url,
                                file_type,
                                uploaded_at
                            )
                            VALUES (
                                :request_id,
                                :file_name,
                                :file_url,
                                :file_type,
                                NOW()
                            )
                        """),
                        {
                            "request_id": request_id,
                            "file_name": saved["file_name"],
                            "file_url": saved["file_url"],
                            "file_type": saved["file_type"],
                        },
                    )

            db.session.commit()

            flash(
                "Gửi yêu cầu trở thành Giảng viên thành công. "
                "Vui lòng chờ Admin xét duyệt.",
                "success"
            )

        except ValueError as exc:

            db.session.rollback()

            for path in saved_files:
                try:
                    path.unlink(missing_ok=True)
                except OSError:
                    pass

            flash(str(exc), "danger")

        except SQLAlchemyError:

            db.session.rollback()

            for path in saved_files:
                try:
                    path.unlink(missing_ok=True)
                except OSError:
                    pass

            current_app.logger.exception(
                "Lỗi gửi yêu cầu Giảng viên user_id=%s",
                user_id
            )

            flash(
                "Không thể gửi yêu cầu. Vui lòng thử lại.",
                "danger"
            )

        except OSError:

            db.session.rollback()

            for path in saved_files:
                try:
                    path.unlink(missing_ok=True)
                except OSError:
                    pass

            current_app.logger.exception(
                "Lỗi lưu tài liệu minh chứng."
            )

            flash(
                "Không thể lưu tài liệu minh chứng.",
                "danger"
            )

        return redirect(
            url_for("learner.lecturer_application")
        )

    # =====================================
    # 3. HIỂN THỊ GIAO DIỆN
    # =====================================

    return render_template(
        "learner/lecturer_application.html",
        latest_request=latest_request,
    )