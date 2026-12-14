
# Các hàm dùng chung cho chức năng thanh toán AI.

from functools import wraps

from flask import abort
from flask_login import current_user, login_required


def billing_user_required(view):
    """
    Cho phép Learner và Lecturer sử dụng chức năng thanh toán AI.

    Điều kiện:
    - Người dùng đã đăng nhập.
    - Vai trò là LEARNER hoặc LECTURER.
    - Tài khoản đang hoạt động.
    """

    @wraps(view)
    @login_required
    def wrapped(*args, **kwargs):

        # Lấy vai trò và trạng thái tài khoản hiện tại.
        role_name = getattr(current_user, "role_name", None)
        account_status = getattr(current_user, "account_status", None)

        # Chỉ Learner và Lecturer được mua gói AI.
        if role_name not in {"LEARNER", "LECTURER"}:
            abort(403)

        # Tài khoản bị khóa không được thanh toán.
        if account_status != "ACTIVE":
            abort(403)

        return view(*args, **kwargs)

    return wrapped
