# Hướng dẫn cập nhật quy tắc xuất bản và giao diện học Flashcard


### Quy tắc xuất bản khóa học

- Tối thiểu 3 bài học hợp lệ.
- Tổng tối thiểu 30 Flashcard item hợp lệ khác nhau trong khóa học.
- Bài học hợp lệ khi có `theory_content` không rỗng sau `TRIM()` hoặc có ít nhất một bộ Flashcard hợp lệ.
- Bộ Flashcard hợp lệ phải có `set_type = 'LECTURER'`, `status = 'ACTIVE'`, cùng `language_id` với khóa học và có ít nhất một từ đang hoạt động với `term`, `meaning` không rỗng.
- Từ vựng được đếm bằng `COUNT(DISTINCT vocabulary_items.item_id)`, vì vậy dùng lại cùng một bộ ở nhiều bài học không làm tăng số lượng từ.
- Server tự tính số lượng từ MySQL; không nhận số đếm từ trình duyệt làm căn cứ xuất bản.

### Quy trình xuất bản bài học

- Bài học mới được tạo ở trạng thái `DRAFT`.
- Có thể chỉnh sửa tên, mô tả và `theory_content`.
- Chỉ xuất bản bài học khi khóa học đã `PUBLISHED` và bài học hợp lệ.
- Có thể ẩn bài học đã xuất bản bằng trạng thái `HIDDEN`.
- Ẩn bài học không xóa nội dung hoặc tiến độ học đã lưu.
- Khi khóa học chuyển `UNPUBLISHED`, nội dung khóa học không còn xuất hiện trong thư viện Flashcard Learner; trạng thái riêng của bài học được giữ lại.

## Các file đã cập nhật

### Lecturer
- `app/lecturer/common.py`: thêm hàm tính số bài học và Flashcard hợp lệ từ MySQL.
- `app/lecturer/courses.py`: áp dụng ngưỡng 3 bài học / 30 từ; sau khi tạo khóa học chuyển thẳng tới trang quản lý bài học.
- `app/lecturer/lessons.py`: thêm chỉnh sửa bài học, xuất bản bài học, ẩn bài học; sau khi tạo bài học chuyển tới trang chỉnh sửa.
- `app/lecturer/flashcards.py`: chỉ cho gắn bộ `LECTURER` đang hoạt động và thuộc quyền Giáo viên.
- `app/templates/lecturer/lessons.html`: hiển thị tiến độ điều kiện xuất bản và thao tác bài học.
- `app/templates/lecturer/lesson_form.html`: trang chỉnh sửa bài học.
- `app/static/css/lecturer-lessons.css`: bổ sung giao diện điều kiện xuất bản và thao tác.

### Learner
- `app/learner/`: Blueprint, decorator và các route dành cho người học.
- `app/templates/learner/`: thư viện Flashcard và trang học lật thẻ.
- `app/static/css/learner.css`: giao diện không gian học tập.
- `app/static/css/flashcard-study.css`: giao diện thẻ hai mặt và điều khiển học.
- `app/static/js/flashcard-study.js`: lật thẻ, chuyển thẻ, phím tắt và gửi kết quả tự đánh giá.
- `app/__init__.py`, `app/auth/routes.py`: đăng ký Blueprint Learner và cho phép Learner đăng nhập vào không gian học tập.

## Cách cập nhật trên máy Windows

1. Sao lưu thư mục project hiện tại hoặc tạo Git commit trước khi thay đổi.
2. Giải nén bản ZIP cập nhật và chép các thư mục `app/`, `docs/`, cùng `README.md`, `requirements.txt`, `config.py` vào project hiện tại.
3. **Giữ lại file `.env` đang dùng trên máy của bạn.** Bản ZIP cập nhật không chứa `.env` và `.venv`.
4. Mở Terminal tại thư mục project, kích hoạt môi trường ảo và cài các thư viện nếu cần:

```powershell
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

5. Kiểm tra cú pháp Python:

```powershell
python -m compileall app
```

6. Kiểm tra các route:

```powershell
flask --app run.py routes
```

Các route mới quan trọng gồm:
- `/lecturer/lessons/<lesson_id>/edit`
- `/lecturer/lessons/<lesson_id>/publish`
- `/lecturer/lessons/<lesson_id>/hide`
- `/learner/dashboard`
- `/learner/flashcards/<set_id>`
- `/learner/flashcards/<set_id>/review`

7. Chạy ứng dụng:

```powershell
flask --app run.py run --debug
```
8. Chạy lại môi trường ảo

## Danh sách kiểm thử thủ công

### Xuất bản khóa học
- 0–2 bài học hợp lệ: không được xuất bản.
- Đủ 3 bài hợp lệ nhưng chỉ có 29 từ hợp lệ: không được xuất bản.
- Có 3 bài hợp lệ và 30 từ hợp lệ khác nhau: được xuất bản.
- Gắn cùng một bộ Flashcard vào nhiều bài học: mỗi item chỉ được tính một lần.
- Bộ COMMON, bộ INACTIVE, khác ngôn ngữ, hoặc từ thiếu `term`/`meaning`: không được tính vào điều kiện xuất bản.
- Nội dung lý thuyết chỉ có khoảng trắng/xuống dòng không được tính là nội dung hợp lệ.

### Xuất bản bài học
- Khóa học chưa xuất bản: không thể xuất bản bài học.
- Khóa học đã xuất bản nhưng bài học không có nội dung hợp lệ: không thể xuất bản.
- Khóa học đã xuất bản và bài học hợp lệ: có thể xuất bản.
- Ẩn bài học: người học không còn nhìn thấy bài học đó, dữ liệu tiến độ cũ vẫn được giữ.

### Học Flashcard
- Learner chỉ thấy bộ PERSONAL của chính mình, bộ COMMON đang hoạt động và bộ LECTURER trong khóa học đã được duyệt, có bài học và khóa học đang xuất bản.
- Không đăng nhập hoặc dùng tài khoản sai vai trò: không được vào khu vực Learner.
- Lật thẻ bằng cách nhấn thẻ hoặc nút “Lật thẻ”.
- Chuyển thẻ bằng nút Trước/Tiếp theo hoặc phím mũi tên.
- Chọn “Chưa nhớ”, “Đang học” hoặc “Đã nhớ”: trạng thái trong `learning_progress` được cập nhật và một bản ghi được thêm vào `review_sessions`.
- Nội dung Flashcard gốc không bị thay đổi.

## Giới hạn cần biết

- Bản cập nhật chưa triển khai khu vực Admin và hồ sơ người dùng; đó là giai đoạn tiếp theo.
- Chưa nối việc tự đánh giá Flashcard với thuật toán tạo lịch ôn trong `review_schedules`; phần này thuộc UC09 và cần thống nhất quy tắc lập lịch riêng.
- Môi trường tạo bản ZIP không có kết nối tới MySQL của máy bạn, vì vậy cần chạy kiểm thử tích hợp thực tế sau khi chép code vào project local.

Lệnh tạo tài khoảng Admin và Lecturer
.venv\Scripts\Activate.ps1

flask --app run.py create-admin