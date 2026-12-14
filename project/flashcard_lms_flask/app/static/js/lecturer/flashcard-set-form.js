
document.addEventListener("DOMContentLoaded", function () {
    "use strict";

    // Lấy danh sách chọn ngôn ngữ và chủ đề
    const languageSelect = document.getElementById("language_id");
    const topicSelect = document.getElementById("topic_id");

    // Không thực hiện nếu trang không có hai thành phần này
    if (!languageSelect || !topicSelect) {
        return;
    }

    // Lọc chủ đề theo ngôn ngữ được chọn
    function filterTopics() {
        const languageId = languageSelect.value;

        Array.from(topicSelect.options).forEach(function (option) {
            // Giữ nguyên lựa chọn mặc định
            if (!option.value) {
                return;
            }

            // Kiểm tra chủ đề có thuộc ngôn ngữ đang chọn không
            const matches = option.dataset.languageId === languageId;

            // Ẩn chủ đề không thuộc ngôn ngữ
            option.hidden = !matches;

            // Bỏ lựa chọn nếu chủ đề không còn phù hợp
            if (!matches && option.selected) {
                topicSelect.value = "";
            }
        });
    }

    // Lọc lại chủ đề khi người dùng thay đổi ngôn ngữ
    languageSelect.addEventListener("change", filterTopics);

    // Lọc ngay khi trang được mở
    filterTopics();
});
