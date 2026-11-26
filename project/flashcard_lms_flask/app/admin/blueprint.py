# khai báo Blueprint riêng cho Admin. Các đường dẫn quản trị sẽ bắt đầu bằng /admin.
from flask import Blueprint

admin_bp = Blueprint(
    "admin",
    __name__,
    url_prefix="/admin",
)