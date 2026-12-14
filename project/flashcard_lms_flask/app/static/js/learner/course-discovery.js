
document.addEventListener("DOMContentLoaded", function () {
    "use strict";

    const languageSelect = document.getElementById("courseLanguage");
    const topicSelect = document.getElementById("courseTopic");

    if (!languageSelect || !topicSelect) {
        return;
    }

    function filterTopics() {
        const languageId = languageSelect.value;

        Array.from(topicSelect.options).forEach(function (option) {
            if (!option.value) {
                option.hidden = false;
                return;
            }

            const matches =
                !languageId ||
                option.dataset.languageId === languageId;

            option.hidden = !matches;

            if (!matches && option.selected) {
                topicSelect.value = "";
            }
        });
    }

    languageSelect.addEventListener("change", filterTopics);
    filterTopics();
});
