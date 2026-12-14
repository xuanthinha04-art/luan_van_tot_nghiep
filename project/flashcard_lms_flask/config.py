# //Cấu hình ứng dụng
import os
from urllib.parse import quote_plus

from dotenv import load_dotenv

load_dotenv()


class Config:
    SECRET_KEY = os.getenv("SECRET_KEY", "dev-only-change-me-before-sharing")
    SQLALCHEMY_TRACK_MODIFICATIONS = False
    SQLALCHEMY_ENGINE_OPTIONS = {
        "pool_pre_ping": True,
        "pool_recycle": 280,
        "connect_args": {"charset": "utf8mb4"},
    }

    # ========================================
    # CẤU HÌNH TẢI ẢNH FLASHCARD
    # ========================================

    # Thư mục lưu ảnh Flashcard trên máy chủ.
    BASE_DIR = os.path.abspath(os.path.dirname(__file__))

    FLASHCARD_UPLOAD_FOLDER = os.path.join(
        BASE_DIR,
        "app",
        "static",
        "uploads",
        "flashcards"
    )

    # Giới hạn tổng dung lượng một lần gửi biểu mẫu: 25 MB.
    MAX_CONTENT_LENGTH = 25 * 1024 * 1024

    # Giới hạn dung lượng một ảnh: 4 MB.
    MAX_FLASHCARD_IMAGE_SIZE = 4 * 1024 * 1024
    
    # Giới hạn tối đa 20 triệu điểm ảnh để hạn chế ảnh quá lớn.
    MAX_FLASHCARD_IMAGE_PIXELS = 20_000_000

    # Số Flashcard tối đa được gửi trong một lần.
    MAX_FLASHCARD_ITEMS_PER_REQUEST = 30

    # Chỉ chấp nhận các định dạng ảnh thông dụng.
    ALLOWED_FLASHCARD_IMAGE_EXTENSIONS = {
        "jpg",
        "jpeg",
        "png",
        "webp"
    }

    DB_HOST = os.getenv("DB_HOST", "127.0.0.1")
    DB_PORT = os.getenv("DB_PORT", "3306")
    DB_NAME = os.getenv("DB_NAME", "flashcard_lms")
    DB_USER = os.getenv("DB_USER", "root")
    DB_PASSWORD = os.getenv("DB_PASSWORD", "")

    SQLALCHEMY_DATABASE_URI = (
        f"mysql+pymysql://{quote_plus(DB_USER)}:{quote_plus(DB_PASSWORD)}"
        f"@{DB_HOST}:{DB_PORT}/{DB_NAME}?charset=utf8mb4"
    )
