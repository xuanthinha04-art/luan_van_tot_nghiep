
document.addEventListener("DOMContentLoaded", function () {
    "use strict";

    // Lấy danh sách ngôn ngữ và chủ đề.
    const languageSelect = document.getElementById("language_id");
    const topicSelect = document.getElementById("topic_id");

    if (!languageSelect || !topicSelect) {
        return;
    }

    // Chỉ hiển thị chủ đề thuộc ngôn ngữ đang chọn.
    function filterTopicsByLanguage() {
        const selectedLanguageId = languageSelect.value;

        Array.from(topicSelect.options).forEach(function (option) {
            if (!option.value) {
                option.hidden = false;
                option.disabled = false;
                return;
            }

            const matchesLanguage =
                option.dataset.languageId === selectedLanguageId;

            option.hidden = !matchesLanguage;
            option.disabled = !matchesLanguage;
        });

        // Bỏ chủ đề cũ nếu không còn thuộc ngôn ngữ mới.
        const selectedOption = topicSelect.selectedOptions[0];

        if (
            selectedOption &&
            selectedOption.value &&
            selectedOption.disabled
        ) {
            topicSelect.value = "";
        }
    }

    languageSelect.addEventListener(
        "change",
        filterTopicsByLanguage
    );

    filterTopicsByLanguage();
});
