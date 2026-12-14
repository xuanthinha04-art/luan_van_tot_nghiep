
document.addEventListener("DOMContentLoaded", function () {
    "use strict";

    // =====================================
    // 1. LỌC CHỦ ĐỀ THEO NGÔN NGỮ
    // =====================================

    const languageSelect = document.getElementById("language_id");
    const topicSelect = document.getElementById("topic_id");

    if (languageSelect && topicSelect) {
        function filterTopics() {
            const languageId = languageSelect.value;

            Array.from(topicSelect.options).forEach(function (option) {
                if (!option.value) return;

                const matches = option.dataset.languageId === languageId;
                option.hidden = !matches;

                if (!matches && option.selected) {
                    topicSelect.value = "";
                }
            });
        }

        languageSelect.addEventListener("change", filterTopics);
        filterTopics();
    }

    // =====================================
    // 2. CHO PHÉP NHẤN TAB TRONG TEXTAREA
    // =====================================

    const vocabularyTextarea = document.getElementById(
        "vocabulary_entries"
    );

    if (vocabularyTextarea) {
        vocabularyTextarea.addEventListener("keydown", function (event) {
            if (event.key === "Tab") {
                // Không chuyển sang ô tiếp theo
                event.preventDefault();

                const start = this.selectionStart;
                const end = this.selectionEnd;

                // Chèn ký tự Tab tại vị trí con trỏ
                this.setRangeText(
                    "\t",
                    start,
                    end,
                    "end"
                );

                // Thông báo nội dung đã thay đổi
                this.dispatchEvent(
                    new Event("input", { bubbles: true })
                );
            }
        });
    }
});
