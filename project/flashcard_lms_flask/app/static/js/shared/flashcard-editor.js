
/**
 * FLASHCARD EDITOR
 * Dùng chung cho Admin, Lecturer và Learner.
 *
 * Chức năng:
 * - Thêm và xóa thẻ Flashcard.
 * - Di chuyển thẻ lên/xuống.
 * - Kéo thả để sắp xếp thứ tự.
 * - Chọn ảnh từ máy tính và xem trước.
 * - Xóa ảnh đã chọn.
 * - Dán dữ liệu từ Excel hoặc bảng văn bản.
 * - Chuyển đổi giữa hai phương thức nhập liệu.
 */

(() => {
    "use strict";

    /**
     * Khởi tạo tất cả trình soạn thẻ trên trang.
     */
    function initializeFlashcardEditors() {
        const editors = document.querySelectorAll(
            "[data-flashcard-editor]"
        );

        editors.forEach((editor) => {
            initializeEditor(editor);
        });
    }

    /**
     * Khởi tạo một trình soạn thẻ.
     */
    function initializeEditor(root) {
        // Tránh khởi tạo cùng một editor nhiều lần.
        if (root.dataset.initialized === "true") {
            return;
        }

        const cardList = root.querySelector("[data-card-list]");
        const cardTemplate = root.querySelector("[data-card-template]");
        const addCardButton = root.querySelector("[data-add-card]");
        const parseButton = root.querySelector("[data-parse-paste]");
        const pasteInput = root.querySelector("[data-paste-input]");
        const feedback = root.querySelector("[data-editor-feedback]");

        // Kiểm tra những thành phần bắt buộc.
        if (!cardList || !cardTemplate || !addCardButton) {
            console.error("Flashcard Editor thiếu thành phần HTML cần thiết.");
            return;
        }

        root.dataset.initialized = "true";

        let draggedCard = null;

        /**
         * Hiển thị thông báo cho người dùng.
         */
        function showFeedback(message, type = "success") {
            if (!feedback) {
                return;
            }

            feedback.textContent = message;
            feedback.classList.remove("is-error", "is-success");
            feedback.classList.add(
                type === "error" ? "is-error" : "is-success"
            );
        }

        /**
         * Chuyển đổi giữa tab nhập thủ công và tab dán dữ liệu.
         */
        function switchTab(tabName) {
            const tabs = root.querySelectorAll("[data-editor-tab]");
            const panels = root.querySelectorAll("[data-editor-panel]");

            tabs.forEach((tab) => {
                const isActive = tab.dataset.editorTab === tabName;

                // Xóa trạng thái active cũ và cập nhật tab hiện tại.
                tab.classList.remove("active");
                tab.classList.toggle("is-active", isActive);

                tab.setAttribute("aria-selected", String(isActive));
            });

            panels.forEach((panel) => {
                panel.hidden = panel.dataset.editorPanel !== tabName;
            });
        }

        /**
         * Giải phóng URL ảnh xem trước để tránh chiếm bộ nhớ.
         */
        function revokePreviewUrl(card) {
            const previewUrl = card.dataset.previewUrl;

            if (previewUrl) {
                URL.revokeObjectURL(previewUrl);
                delete card.dataset.previewUrl;
            }
        }

        /**
         * Xóa ảnh đã chọn và đưa khu vực ảnh về trạng thái ban đầu.
         */
        function clearCardImage(card) {
            const imageInput = card.querySelector("[data-image-input]");
            const imagePreview = card.querySelector("[data-image-preview]");
            const imagePlaceholder = card.querySelector(
                "[data-image-placeholder]"
            );

            revokePreviewUrl(card);

            if (imageInput) {
                imageInput.value = "";
            }

            if (imagePreview) {
                imagePreview.removeAttribute("src");
                imagePreview.hidden = true;
            }

            if (imagePlaceholder) {
                imagePlaceholder.hidden = false;
            }
        }

        /**
         * Tạo một thẻ Flashcard từ HTML template.
         */
        function createCard(data = {}) {
            const fragment = cardTemplate.content.cloneNode(true);
            const card = fragment.querySelector("[data-flashcard-card]");

            if (!card) {
                console.error("Không tìm thấy data-flashcard-card trong template.");
                return null;
            }

            const termInput = card.querySelector("[data-term]");
            const meaningInput = card.querySelector("[data-meaning]");
            const exampleInput = card.querySelector("[data-example]");

            if (termInput) {
                termInput.value = data.term || "";
            }

            if (meaningInput) {
                meaningInput.value = data.meaning || "";
            }

            if (exampleInput) {
                exampleInput.value = data.example || "";
            }

            cardList.appendChild(fragment);

            updateCardNumbers();

            return card;
        }

        /**
         * Cập nhật số thứ tự và trạng thái nút di chuyển.
         */
        function updateCardNumbers() {
            const cards = Array.from(
                cardList.querySelectorAll("[data-flashcard-card]")
            );

            // Cập nhật tổng số thẻ đang có.
            const countElement = root.querySelector("[data-card-count]");

            if (countElement) {
                countElement.textContent = `${cards.length} thẻ`;
            }

            // Cập nhật số thứ tự và trạng thái các nút.
            cards.forEach((card, index) => {
                const numberElement = card.querySelector("[data-card-number]");
                const moveUpButton = card.querySelector("[data-move-up]");
                const moveDownButton = card.querySelector("[data-move-down]");

                if (numberElement) {
                    numberElement.textContent = `Thẻ ${index + 1}`;
                }

                if (moveUpButton) {
                    moveUpButton.disabled = index === 0;
                }

                if (moveDownButton) {
                    moveDownButton.disabled = index === cards.length - 1;
                }
            });
        }

        /**
         * Kiểm tra danh sách thẻ có dữ liệu hay không.
         * Dùng để hỏi xác nhận trước khi thay thế bằng dữ liệu dán.
         */
        function hasCardContent() {
            const cards = cardList.querySelectorAll("[data-flashcard-card]");

            return Array.from(cards).some((card) => {
                const term = card.querySelector("[data-term]")?.value.trim();
                const meaning = card.querySelector("[data-meaning]")?.value.trim();
                const example = card.querySelector("[data-example]")?.value.trim();
                const image = card.querySelector("[data-image-input]");

                return (
                    term ||
                    meaning ||
                    example ||
                    (image && image.files.length > 0)
                );
            });
        }

        /**
         * Xóa toàn bộ thẻ hiện tại.
         */
        function clearAllCards() {
            const cards = cardList.querySelectorAll("[data-flashcard-card]");

            cards.forEach((card) => {
                revokePreviewUrl(card);
            });

            cardList.replaceChildren();
        }

        /**
         * Xóa một thẻ.
         * Luôn duy trì ít nhất một thẻ trống để người dùng tiếp tục nhập.
         */
        function removeCard(card) {
            const cards = cardList.querySelectorAll("[data-flashcard-card]");

            if (cards.length === 1) {
                const termInput = card.querySelector("[data-term]");
                const meaningInput = card.querySelector("[data-meaning]");
                const exampleInput = card.querySelector("[data-example]");

                if (termInput) termInput.value = "";
                if (meaningInput) meaningInput.value = "";
                if (exampleInput) exampleInput.value = "";

                clearCardImage(card);
            } else {
                clearCardImage(card);
                card.remove();
            }

            updateCardNumbers();
        }

        /**
         * Di chuyển thẻ lên hoặc xuống một vị trí.
         */
        function moveCard(card, direction) {
            if (direction === "up") {
                const previousCard = card.previousElementSibling;

                if (previousCard) {
                    cardList.insertBefore(card, previousCard);
                }
            }

            if (direction === "down") {
                const nextCard = card.nextElementSibling;

                if (nextCard) {
                    cardList.insertBefore(nextCard, card);
                }
            }

            updateCardNumbers();
        }

        /**
         * Tìm vị trí thẻ gần con trỏ chuột nhất khi kéo thả.
         */
        function getDragAfterElement(container, mouseY) {
            const otherCards = [
                ...container.querySelectorAll(
                    "[data-flashcard-card]:not(.is-dragging)"
                )
            ];

            return otherCards.reduce(
                (closest, card) => {
                    const box = card.getBoundingClientRect();
                    const offset = mouseY - box.top - box.height / 2;

                    if (offset < 0 && offset > closest.offset) {
                        return {
                            offset: offset,
                            element: card
                        };
                    }

                    return closest;
                },
                {
                    offset: Number.NEGATIVE_INFINITY,
                    element: null
                }
            ).element;
        }

        /**
         * Xử lý chọn ảnh từ máy tính.
         */
        function handleImageChange(imageInput) {
            const card = imageInput.closest("[data-flashcard-card]");

            if (!card) {
                return;
            }

            const file = imageInput.files[0];

            if (!file) {
                clearCardImage(card);
                return;
            }

            // Kiểm tra định dạng ảnh ở phía giao diện.
            const allowedTypes = [
                "image/jpeg",
                "image/png",
                "image/webp"
            ];

            if (!allowedTypes.includes(file.type)) {
                clearCardImage(card);
                showFeedback(
                    "Chỉ chấp nhận ảnh JPG, PNG hoặc WEBP.",
                    "error"
                );
                return;
            }

            revokePreviewUrl(card);

            const previewUrl = URL.createObjectURL(file);
            card.dataset.previewUrl = previewUrl;

            const imagePreview = card.querySelector("[data-image-preview]");
            const imagePlaceholder = card.querySelector(
                "[data-image-placeholder]"
            );

            if (imagePreview) {
                imagePreview.src = previewUrl;
                imagePreview.hidden = false;
            }

            if (imagePlaceholder) {
                imagePlaceholder.hidden = true;
            }

            showFeedback("Đã chọn ảnh thành công.");
        }

        /**
         * Xử lý dữ liệu dán từ Excel hoặc văn bản.
         *
         * Quy ước:
         * Cột 1: Thuật ngữ
         * Cột 2: Nghĩa
         * Cột 3: Ví dụ (không bắt buộc)
         */
        function parsePasteData() {
            if (!pasteInput) {
                return;
            }

            const rawText = pasteInput.value;

            if (!rawText.trim()) {
                showFeedback("Vui lòng nhập dữ liệu trước khi xử lý.", "error");
                return;
            }

            const lines = rawText
                .replace(/\r\n/g, "\n")
                .replace(/\r/g, "\n")
                .split("\n")
                .map((line, index) => ({
                    content: line,
                    lineNumber: index + 1
                }))
                .filter((item) => item.content.trim() !== "");

            const parsedCards = [];

            for (const line of lines) {
                const columns = line.content.split("\t");

                if (columns.length < 2 || columns.length > 3) {
                    showFeedback(
                        `Dòng ${line.lineNumber}: cần có 2 hoặc 3 cột, ngăn cách bằng phím Tab.`,
                        "error"
                    );
                    return;
                }

                const term = columns[0].trim();
                const meaning = columns[1].trim();
                const example = columns.length === 3
                    ? columns[2].trim()
                    : "";

                if (!term || !meaning) {
                    showFeedback(
                        `Dòng ${line.lineNumber}: thuật ngữ và nghĩa không được để trống.`,
                        "error"
                    );
                    return;
                }

                parsedCards.push({
                    term: term,
                    meaning: meaning,
                    example: example
                });
            }

            if (parsedCards.length === 0) {
                showFeedback("Không tìm thấy dữ liệu Flashcard hợp lệ.", "error");
                return;
            }

            // Không tự ý xóa dữ liệu người dùng đang nhập.
            if (
                hasCardContent() &&
                !window.confirm(
                    "Dữ liệu dán sẽ thay thế toàn bộ các thẻ đang nhập. Bạn có chắc chắn?"
                )
            ) {
                return;
            }

            clearAllCards();

            parsedCards.forEach((cardData) => {
                createCard(cardData);
            });

            switchTab("manual");

            showFeedback(
                `Đã tạo ${parsedCards.length} thẻ Flashcard từ dữ liệu dán.`
            );
        }

        /**
         * Xử lý các nút trong trình soạn thẻ.
         */
        root.addEventListener("click", (event) => {
            const target = event.target;

            const tabButton = target.closest("[data-editor-tab]");

            if (tabButton) {
                switchTab(tabButton.dataset.editorTab);
                return;
            }

            if (target.closest("[data-add-card]")) {
                createCard();
                showFeedback("Đã thêm một thẻ Flashcard mới.");
                return;
            }

            const card = target.closest("[data-flashcard-card]");

            if (!card) {
                return;
            }

            if (target.closest("[data-move-up]")) {
                moveCard(card, "up");
                return;
            }

            if (target.closest("[data-move-down]")) {
                moveCard(card, "down");
                return;
            }

            if (target.closest("[data-remove-card]")) {
                removeCard(card);
                showFeedback("Đã xóa thẻ Flashcard.");
                return;
            }

            if (target.closest("[data-remove-image]")) {
                clearCardImage(card);
                showFeedback("Đã xóa ảnh khỏi thẻ.");
            }
        });

        /**
         * Xử lý chọn ảnh.
         */
        root.addEventListener("change", (event) => {
            if (event.target.matches("[data-image-input]")) {
                handleImageChange(event.target);
            }
        });

        /**
         * Xử lý nút phân tích dữ liệu dán.
         */
        if (parseButton) {
            parseButton.addEventListener("click", parsePasteData);
        }
        /**
         * Cho phép sử dụng phím Tab để phân tách các cột
         * ngay trong ô nhập dữ liệu.
         */
        if (pasteInput) {
            pasteInput.addEventListener("keydown", (event) => {
                if (event.key !== "Tab") {
                    return;
                }

                // Ngăn trình duyệt chuyển sang thành phần tiếp theo.
                event.preventDefault();

                const start = pasteInput.selectionStart;
                const end = pasteInput.selectionEnd;

                // Chèn một ký tự Tab tại vị trí con trỏ.
                const currentValue = pasteInput.value;

                pasteInput.value =
                    currentValue.substring(0, start) +
                    "\t" +
                    currentValue.substring(end);

                // Đưa con trỏ về ngay sau ký tự Tab vừa chèn.
                pasteInput.selectionStart = start + 1;
                pasteInput.selectionEnd = start + 1;
            });
        }

        /**
         * Xử lý kéo thả thẻ Flashcard.
         */
        cardList.addEventListener("dragstart", (event) => {
            const card = event.target.closest("[data-flashcard-card]");
            const dragHandle = event.target.closest("[data-drag-handle]");

            // Chỉ bắt đầu kéo khi người dùng thao tác trên tay nắm.
            if (!card || !dragHandle) {
                event.preventDefault();
                return;
            }

            draggedCard = card;
            card.classList.add("is-dragging");

            if (event.dataTransfer) {
                event.dataTransfer.effectAllowed = "move";
                event.dataTransfer.setData("text/plain", "flashcard");
            }
        });

        cardList.addEventListener("dragover", (event) => {
            if (!draggedCard) {
                return;
            }

            event.preventDefault();

            const afterElement = getDragAfterElement(
                cardList,
                event.clientY
            );

            if (afterElement === null) {
                cardList.appendChild(draggedCard);
            } else {
                cardList.insertBefore(draggedCard, afterElement);
            }
        });

        cardList.addEventListener("drop", (event) => {
            if (draggedCard) {
                event.preventDefault();
            }
        });

        cardList.addEventListener("dragend", () => {
            if (draggedCard) {
                draggedCard.classList.remove("is-dragging");
                draggedCard = null;
            }

            updateCardNumbers();
        });

        // Đảm bảo luôn có ít nhất một thẻ khi mở trình soạn thẻ.
        if (
            cardList.querySelectorAll("[data-flashcard-card]").length === 0
        ) {
            createCard();
        }

        updateCardNumbers();
    }

    // Chờ HTML tải xong trước khi khởi tạo.
    if (document.readyState === "loading") {
        document.addEventListener(
            "DOMContentLoaded",
            initializeFlashcardEditors
        );
    } else {
        initializeFlashcardEditors();
    }
})();
