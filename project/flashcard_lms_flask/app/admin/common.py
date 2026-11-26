# Các hàm dùng chung, kiểm tra quyền và truy vấn
from functools import wraps

from flask import abort
from flask_login import current_user, login_required


def admin_required(view):
    """
    Chỉ cho phép Admin đang đăng nhập
    và có tài khoản hoạt động truy cập.
    """

    @wraps(view)
    @login_required
    def wrapped(*args, **kwargs):

        if getattr(current_user, "role_name", None) != "ADMIN":
            abort(403)

        if getattr(current_user, "account_status", None) != "ACTIVE":
            abort(403)

        return view(*args, **kwargs)

    return wrapped