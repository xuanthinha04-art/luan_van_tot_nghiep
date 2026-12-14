
import re
import uuid
from pathlib import Path

from flask import (
    Blueprint,
    abort,
    current_app,
    flash,
    redirect,
    render_template,
    request,
    url_for,
)
from flask_login import current_user, login_required
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from app.extensions import db


profile_bp = Blueprint("profile", __name__, url_prefix="/profile")

MAX_AVATAR_SIZE = 2 * 1024 * 1024


def get_profile():
    return db.session.execute(
        text("""
            SELECT
                u.user_id,
                u.full_name,
                u.email,
                u.avatar_url,
                u.phone_number,
                u.registered_at,
                r.role_name
            FROM users u
            JOIN roles r ON r.role_id = u.role_id
            WHERE u.user_id = :user_id
            LIMIT 1
        """),
        {"user_id": current_user.user_id},
    ).mappings().first()


def save_avatar(upload):
    if not upload or not upload.filename:
        return None

    content = upload.read(MAX_AVATAR_SIZE + 1)

    if not content:
        raise ValueError("Ảnh đại diện không có dữ liệu.")

    if len(content) > MAX_AVATAR_SIZE:
        raise ValueError("Ảnh đại diện không được vượt quá 2 MB.")

    # Kiểm tra chữ ký file, không tin phần mở rộng do trình duyệt gửi lên.
    if content.startswith(b"\x89PNG\r\n\x1a\n"):
        extension = ".png"
    elif content.startswith(b"\xff\xd8\xff"):
        extension = ".jpg"
    elif (
        len(content) >= 12
        and content[:4] == b"RIFF"
        and content[8:12] == b"WEBP"
    ):
        extension = ".webp"
    else:
        raise ValueError("Chỉ chấp nhận ảnh PNG, JPG hoặc WEBP.")

    filename = f"{uuid.uuid4().hex}{extension}"

    avatar_dir = (
        Path(current_app.static_folder)
        / "uploads"
        / "avatars"
    )
    avatar_dir.mkdir(parents=True, exist_ok=True)

    destination = avatar_dir / filename
    destination.write_bytes(content)

    return url_for(
        "static",
        filename=f"uploads/avatars/{filename}",
    )


def delete_old_avatar(old_url):
    if not old_url:
        return

    prefix = "/static/uploads/avatars/"

    if not old_url.startswith(prefix):
        return

    filename = old_url[len(prefix):]

    # Chỉ xóa file do hệ thống tạo trong thư mục avatar.
    if Path(filename).name != filename:
        return

    path = (
        Path(current_app.static_folder)
        / "uploads"
        / "avatars"
        / filename
    )

    try:
        if path.is_file():
            path.unlink()
    except OSError:
        current_app.logger.warning(
            "Không thể xóa ảnh đại diện cũ: %s",
            filename,
        )


@profile_bp.route("/", methods=["GET", "POST"])
@login_required
def my_profile():
    if current_user.account_status != "ACTIVE":
        abort(403)

    profile = get_profile()

    if not profile:
        abort(404)

    if request.method == "POST":
        full_name = " ".join(
            request.form.get("full_name", "").split()
        )
        phone_number = request.form.get(
            "phone_number", ""
        ).strip()

        if not full_name:
            flash("Họ và tên không được để trống.", "danger")
            return redirect(url_for("profile.my_profile"))

        if len(full_name) > 100:
            flash("Họ và tên không được vượt quá 100 ký tự.", "danger")
            return redirect(url_for("profile.my_profile"))

        if phone_number:
            if not re.fullmatch(r"(?:\+84|0)\d{9,10}", phone_number):
                flash(
                    "Số điện thoại không đúng định dạng. "
                    "Ví dụ: 0912345678.",
                    "danger",
                )
                return redirect(url_for("profile.my_profile"))

        old_avatar = profile["avatar_url"]
        new_avatar = None

        try:
            upload = request.files.get("avatar")
            if upload and upload.filename:
                new_avatar = save_avatar(upload)

            avatar_url = (
                new_avatar
                if new_avatar
                else old_avatar
            )

            db.session.execute(
                text("""
                    UPDATE users
                    SET
                        full_name = :full_name,
                        phone_number = :phone_number,
                        avatar_url = :avatar_url,
                        updated_at = NOW()
                    WHERE user_id = :user_id
                """),
                {
                    "full_name": full_name,
                    "phone_number": phone_number or None,
                    "avatar_url": avatar_url,
                    "user_id": current_user.user_id,
                },
            )

            db.session.commit()

            # Cập nhật đối tượng đăng nhập hiện tại.
            current_user.full_name = full_name
            current_user.avatar_url = avatar_url

            if new_avatar and old_avatar != new_avatar:
                delete_old_avatar(old_avatar)

            flash("Cập nhật hồ sơ thành công.", "success")

        except ValueError as exc:
            db.session.rollback()
            if new_avatar:
                delete_old_avatar(new_avatar)
            flash(str(exc), "danger")

        except SQLAlchemyError:
            db.session.rollback()
            current_app.logger.exception(
                "Không thể cập nhật hồ sơ user_id=%s",
                current_user.user_id,
            )
            flash(
                "Không thể lưu hồ sơ. Vui lòng thử lại.",
                "danger",
            )

        return redirect(url_for("profile.my_profile"))

    profile = get_profile()

    templates = {
        "ADMIN": "profile/admin.html",
        "LECTURER": "profile/lecturer.html",
        "LEARNER": "profile/learner.html",
    }

    template = templates.get(profile["role_name"])

    if not template:
        abort(403)

    return render_template(
        template,
        profile=dict(profile),
    )
