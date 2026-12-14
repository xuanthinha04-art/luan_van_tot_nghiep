
document.addEventListener("DOMContentLoaded", function () {
    "use strict";

    const sourceSelect = document.getElementById("practiceSet");
    const questionTypeSelect = document.getElementById("questionType");
    const countInfo = document.getElementById("practiceCountInfo");

    if (!sourceSelect || !questionTypeSelect || !countInfo) {
        return;
    }

    function getMatchingGroupCount(totalItems) {
        if (totalItems < 2) {
            return 0;
        }

        const fullGroups = Math.floor(totalItems / 4);
        const remainder = totalItems % 4;

        if (remainder === 1) {
            return fullGroups;
        }

        if (remainder > 1) {
            return fullGroups + 1;
        }

        return fullGroups;
    }

    function updateQuestionCount() {
        const selectedOption =
            sourceSelect.options[sourceSelect.selectedIndex];

        const totalItems = Number(
            selectedOption?.dataset.itemCount || 0
        );

        const questionType = questionTypeSelect.value;

        if (!totalItems) {
            countInfo.textContent =
                "Vui lòng chọn bộ Flashcard có từ vựng hợp lệ.";
            return;
        }

        if (questionType === "MATCHING") {
            const groupCount = getMatchingGroupCount(totalItems);

            if (groupCount === 0) {
                countInfo.textContent =
                    "Cần ít nhất 2 từ để tạo bài ghép từ.";
                return;
            }

            countInfo.textContent =
                `Sử dụng toàn bộ ${totalItems} từ, ` +
                `chia thành ${groupCount} nhóm ghép.`;
            return;
        }

        countInfo.textContent =
            `Tự động tạo ${totalItems} câu hỏi ` +
            `từ toàn bộ ${totalItems} Flashcard.`;
    }

    sourceSelect.addEventListener("change", updateQuestionCount);
    questionTypeSelect.addEventListener("change", updateQuestionCount);

    updateQuestionCount();
});
