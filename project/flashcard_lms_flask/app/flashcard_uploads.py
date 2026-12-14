
import os
import uuid
import warnings

from flask import current_app
from PIL import Image, ImageOps, UnidentifiedImageError


# Ánh xạ phần mở rộng với định dạng ảnh thực tế của Pillow.
EXTENSION_FORMATS = {
    "jpg": "JPEG",
    "jpeg": "JPEG",
    "png": "PNG",
    "webp": "WEBP",
}

# Tạo phần mở rộng chuẩn để đặt tên file.
FORMAT_EXTENSIONS = {
    "JPEG": "jpg",
    "PNG": "png",
    "WEBP": "webp",
}


def delete_flashcard_image(filename):
    """
    Xóa ảnh đã lưu nếu quá trình lưu Flashcard thất bại.

    Chỉ xử lý tên file do ứng dụng tạo, không nhận đường dẫn
    tùy ý từ người dùng.
    """

    if not filename:
        return

    # Ngăn việc sử dụng tên file chứa đường dẫn thư mục.
    if os.path.basename(filename) != filename:
        return

    upload_folder = current_app.config["FLASHCARD_UPLOAD_FOLDER"]

    file_path = os.path.join(upload_folder, filename)

    try:
        if os.path.isfile(file_path):
            os.remove(file_path)

    except OSError:
        current_app.logger.exception(
            "Không thể xóa ảnh Flashcard: %s",
            filename
        )


def save_flashcard_image(uploaded_file):
    """
    Kiểm tra và lưu một ảnh Flashcard.

    - Kiểm tra phần mở rộng.
    - Kiểm tra dung lượng file.
    - Kiểm tra nội dung ảnh thực tế bằng Pillow.
    - Giới hạn kích thước ảnh.
    - Tạo tên file ngẫu nhiên.
    - Đọc và mã hóa lại ảnh trước khi lưu.

    Trả về tên file đã lưu.
    Không có ảnh thì trả về None.
    """

    # Không có file hoặc người dùng không chọn ảnh.
    if uploaded_file is None or not uploaded_file.filename:
        return None

    # Lấy phần mở rộng của file.
    extension = os.path.splitext(
        uploaded_file.filename
    )[1].lower().lstrip(".")

    allowed_extensions = current_app.config[
        "ALLOWED_FLASHCARD_IMAGE_EXTENSIONS"
    ]

    if extension not in allowed_extensions:
        raise ValueError(
            "Ảnh phải có định dạng JPG, JPEG, PNG hoặc WEBP."
        )

    # Định dạng ảnh mong đợi theo phần mở rộng.
    expected_format = EXTENSION_FORMATS.get(extension)

    if expected_format is None:
        raise ValueError("Định dạng ảnh không được hỗ trợ.")

    # Lấy giới hạn dung lượng và số điểm ảnh.
    max_file_size = current_app.config[
        "MAX_FLASHCARD_IMAGE_SIZE"
    ]

    max_pixels = current_app.config.get(
        "MAX_FLASHCARD_IMAGE_PIXELS",
        20_000_000
    )

    stream = uploaded_file.stream

    # Kiểm tra dung lượng file thực tế.
    try:
        stream.seek(0, os.SEEK_END)
        file_size = stream.tell()
        stream.seek(0)

    except (AttributeError, OSError):
        raise ValueError(
            "Không thể đọc dữ liệu ảnh tải lên."
        )

    if file_size <= 0:
        raise ValueError("File ảnh đang trống.")

    if file_size > max_file_size:
        raise ValueError(
            "Mỗi ảnh không được vượt quá 4 MB."
        )

    destination_path = None

    try:
        # Chuyển cảnh báo ảnh quá lớn thành lỗi để kiểm tra.
        with warnings.catch_warnings():
            warnings.simplefilter(
                "error",
                Image.DecompressionBombWarning
            )

            # Đọc ảnh lần đầu để kiểm tra định dạng và cấu trúc.
            stream.seek(0)

            with Image.open(stream) as source:
                actual_format = source.format
                width, height = source.size

                # Kiểm tra định dạng ảnh thực tế.
                if actual_format != expected_format:
                    raise ValueError(
                        "Nội dung ảnh không khớp với phần mở rộng file."
                    )

                # Kiểm tra kích thước ảnh.
                if width <= 0 or height <= 0:
                    raise ValueError(
                        "Kích thước ảnh không hợp lệ."
                    )

                if width * height > max_pixels:
                    raise ValueError(
                        "Kích thước ảnh vượt quá giới hạn cho phép."
                    )

                # Kiểm tra cấu trúc file ảnh.
                source.verify()

            # Đọc lại ảnh để giải mã và lưu.
            stream.seek(0)

            with Image.open(stream) as source:
                source.load()

                # Điều chỉnh hướng ảnh theo thông tin EXIF.
                image = ImageOps.exif_transpose(source)

                if actual_format == "JPEG":
                    # JPEG không hỗ trợ nền trong suốt.
                    if (
                        image.mode in ("RGBA", "LA")
                        or (
                            image.mode == "P"
                            and "transparency" in image.info
                        )
                    ):
                        rgba_image = image.convert("RGBA")

                        background = Image.new(
                            "RGB",
                            rgba_image.size,
                            (255, 255, 255)
                        )

                        background.paste(
                            rgba_image,
                            mask=rgba_image.getchannel("A")
                        )

                        image_to_save = background

                    else:
                        image_to_save = image.convert("RGB")

                elif actual_format == "PNG":
                    if image.mode in ("CMYK", "YCbCr"):
                        image_to_save = image.convert("RGB")
                    else:
                        image_to_save = image

                else:
                    # WEBP hỗ trợ RGB, RGBA và L.
                    if image.mode not in ("RGB", "RGBA", "L"):
                        if "A" in image.getbands():
                            image_to_save = image.convert("RGBA")
                        else:
                            image_to_save = image.convert("RGB")
                    else:
                        image_to_save = image

                # Tạo tên file ngẫu nhiên, không sử dụng tên gốc.
                filename = (
                    f"{uuid.uuid4().hex}."
                    f"{FORMAT_EXTENSIONS[actual_format]}"
                )

                upload_folder = current_app.config[
                    "FLASHCARD_UPLOAD_FOLDER"
                ]

                os.makedirs(
                    upload_folder,
                    exist_ok=True
                )

                destination_path = os.path.join(
                    upload_folder,
                    filename
                )

                # Lưu lại ảnh đã được giải mã và chuẩn hóa.
                if actual_format == "JPEG":
                    image_to_save.save(
                        destination_path,
                        format="JPEG",
                        quality=90,
                        optimize=True
                    )

                elif actual_format == "PNG":
                    image_to_save.save(
                        destination_path,
                        format="PNG",
                        optimize=True
                    )

                else:
                    image_to_save.save(
                        destination_path,
                        format="WEBP",
                        quality=90,
                        method=6
                    )

        # Kiểm tra dung lượng ảnh sau khi mã hóa lại.
        saved_size = os.path.getsize(destination_path)

        if saved_size > max_file_size:
            raise ValueError(
                "Ảnh sau khi xử lý vượt quá dung lượng cho phép."
            )

        return filename

    except ValueError:
        # Dọn file nếu đã tạo nhưng quá trình kiểm tra thất bại.
        if destination_path and os.path.isfile(destination_path):
            os.remove(destination_path)

        raise

    except (
        UnidentifiedImageError,
        OSError,
        SyntaxError,
        Image.DecompressionBombError,
        Image.DecompressionBombWarning
    ) as exc:

        # Xóa file dở dang nếu có.
        if destination_path and os.path.isfile(destination_path):
            try:
                os.remove(destination_path)
            except OSError:
                current_app.logger.exception(
                    "Không thể xóa ảnh lỗi."
                )

        raise ValueError(
            "File tải lên không phải ảnh hợp lệ hoặc không thể xử lý."
        ) from exc
