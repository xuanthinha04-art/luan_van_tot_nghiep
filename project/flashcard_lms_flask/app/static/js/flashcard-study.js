
/**
 * FLASHCARD STUDY EXPERIENCE
 * Xử lý:
 * - Hiển thị từ vựng, nghĩa và ví dụ.
 * - Lật thẻ.
 * - Chuyển thẻ trước / tiếp theo.
 * - Đánh giá mức độ ghi nhớ.
 * - Lưu tiến độ học tập qua Flask API.
 * - Hiển thị thống kê khi hoàn thành phiên học.
 */

(() => {
    "use strict";

    document.addEventListener("DOMContentLoaded", () => {
        // =========================================
        // 1. LẤY CÁC PHẦN TỬ HTML
        // =========================================

        const page = document.getElementById("flashcardStudy");

        if (!page) {
            return;
        }

        const flashcardElement = document.getElementById("flashcard");
        const cardTerm = document.getElementById("cardTerm");
        const cardMeaning = document.getElementById("cardMeaning");
        const cardExample = document.getElementById("cardExample");

        const cardPosition = document.getElementById("cardPosition");
        const ratedPosition = document.getElementById("ratedPosition");
        const progressBar = document.getElementById("studyProgressBar");

        const flipButton = document.getElementById("flipButton");
        const previousButton = document.getElementById("previousButton");
        const nextButton = document.getElementById("nextButton");

        const currentMemoryStatus =
            document.getElementById("currentMemoryStatus");

        const saveMessage = document.getElementById("saveMessage");

        const ratingButtons = Array.from(
            document.querySelectorAll("[data-memory-status]")
        );

        const studyStage = document.getElementById("studyCardStage");
        const navigation = document.querySelector(".study-navigation");
        const ratingPanel = document.querySelector(".study-rating-panel");

        const completeSection = document.getElementById("studyComplete");
        const restartButton = document.getElementById("restartButton");

        const reviewForgottenButton =
            document.getElementById("reviewForgottenButton");

        const studyTotalCards =
            document.getElementById("studyTotalCards");

        // =========================================
        // 2. ĐỌC DỮ LIỆU FLASHCARD TỪ BACKEND
        // =========================================

        const dataElement = document.getElementById("flashcardData");

        if (!dataElement) {
            console.error("Không tìm thấy phần tử flashcardData.");
            return;
        }

        let cards = [];

        try {
            cards = JSON.parse(dataElement.textContent);
        } catch (error) {
            console.error("Không thể đọc dữ liệu Flashcard:", error);
            return;
        }

        if (!Array.isArray(cards) || cards.length === 0) {
            console.error("Danh sách Flashcard không hợp lệ hoặc rỗng.");
            return;
        }

        // Giữ danh sách gốc để có thể lọc lại các từ chưa nhớ.
        const allCards = cards;

        // ALL: học toàn bộ bộ Flashcard.
        // FORGOTTEN: chỉ ôn các từ có trạng thái NOT_REMEMBERED.
        let currentSessionMode = "ALL";

        // =========================================
        // 3. CẤU HÌNH TRẠNG THÁI GHI NHỚ
        // =========================================

        const STATUS_LABELS = {
            NEW: "Chưa đánh giá",
            NOT_REMEMBERED: "Chưa nhớ",
            LEARNING: "Đang học",
            REMEMBERED: "Đã nhớ"
        };

        let currentIndex = 0;
        let cardStartedAt = Date.now();
        let isSaving = false;

        // =========================================
        // 4. CẤU HÌNH CSRF VÀ API
        // =========================================

        const reviewUrl = page.dataset.reviewUrl;

        const csrfElement = document.querySelector(
            'meta[name="csrf-token"]'
        );

        const csrfToken = csrfElement
            ? csrfElement.content
            : "";

        // =========================================
        // 5. CÁC HÀM TIỆN ÍCH
        // =========================================

        function getCurrentCard() {
            return cards[currentIndex];
        }

        function getRatedCount() {
            return cards.filter(card => {
                return card.memory_status !== "NEW";
            }).length;
        }

        function setSavingState(saving) {
            isSaving = saving;

            ratingButtons.forEach(button => {
                button.disabled = saving;
            });

            previousButton.disabled =
                saving || currentIndex === 0;

            nextButton.disabled = saving;
        }

        function showMessage(message, isError = false) {
            if (!saveMessage) {
                return;
            }

            saveMessage.textContent = message;

            saveMessage.classList.toggle("error", isError);
        }

        function resetFlip() {
            flashcardElement.classList.remove("is-flipped");

            flashcardElement.setAttribute("aria-pressed", "false");

            flashcardElement.setAttribute(
                "aria-label",
                "Lật thẻ Flashcard"
            );

            const front = flashcardElement.querySelector(
                ".study-card-front"
            );

            const back = flashcardElement.querySelector(
                ".study-card-back"
            );

            front.setAttribute("aria-hidden", "false");
            back.setAttribute("aria-hidden", "true");
        }

        function toggleFlip() {
            const isFlipped =
                flashcardElement.classList.toggle("is-flipped");

            flashcardElement.setAttribute(
                "aria-pressed",
                String(isFlipped)
            );

            flashcardElement.setAttribute(
                "aria-label",
                isFlipped
                    ? "Hiển thị mặt trước"
                    : "Lật thẻ Flashcard"
            );

            const front = flashcardElement.querySelector(
                ".study-card-front"
            );

            const back = flashcardElement.querySelector(
                ".study-card-back"
            );

            front.setAttribute(
                "aria-hidden",
                String(isFlipped)
            );

            back.setAttribute(
                "aria-hidden",
                String(!isFlipped)
            );
        }

        // =========================================
        // 6. CẬP NHẬT TIẾN ĐỘ
        // =========================================

        function updateProgress() {
            const total = cards.length;
            const rated = getRatedCount();

            cardPosition.textContent =
                `Thẻ ${currentIndex + 1} / ${total}`;

            ratedPosition.textContent =
                `Đã tự đánh giá ${rated} / ${total}`;

            const percentage =
                ((currentIndex + 1) / total) * 100;

            progressBar.style.width = `${percentage}%`;

            previousButton.disabled =
                isSaving || currentIndex === 0;

            nextButton.disabled = isSaving;

            nextButton.textContent =
                currentIndex === total - 1
                    ? "Hoàn thành phiên học →"
                    : "Tiếp theo →";
        }

        // =========================================
        // 7. HIỂN THỊ TRẠNG THÁI CỦA THẺ
        // =========================================

        function updateMemoryStatus(card) {
            const status = card.memory_status || "NEW";

            currentMemoryStatus.textContent =
                `Trạng thái: ${STATUS_LABELS[status] || status}`;

            ratingButtons.forEach(button => {
                const buttonStatus = button.dataset.memoryStatus;

                button.classList.toggle(
                    "selected",
                    buttonStatus === status
                );
            });
        }

        // =========================================
        // 8. HIỂN THỊ NỘI DUNG FLASHCARD
        // =========================================

        function renderCard() {
            const card = getCurrentCard();

            if (!card) {
                return;
            }

            if (studyTotalCards) {
                studyTotalCards.textContent = cards.length;
            }

            // Hiển thị từ vựng mặt trước.
            cardTerm.textContent = card.term || "";

            // Hiển thị nghĩa mặt sau.
            cardMeaning.textContent = card.meaning || "";

            // Hiển thị câu ví dụ nếu có.
            cardExample.textContent = card.example || "";

            resetFlip();
            updateMemoryStatus(card);
            updateProgress();

            showMessage("");

            cardStartedAt = Date.now();
        }

        // =========================================
        // 9. CHUYỂN THẺ
        // =========================================

        function goToPreviousCard() {
            if (isSaving || currentIndex <= 0) {
                return;
            }

            currentIndex--;
            renderCard();
        }

        function goToNextCard() {
            if (isSaving) {
                return;
            }

            if (currentIndex < cards.length - 1) {
                currentIndex++;
                renderCard();
                return;
            }

            showCompletion();
        }

        // =========================================
        // 10. TÍNH TOÁN THỜI GIAN HỌC
        // =========================================

        function getDurationSeconds() {
            const elapsed = Math.floor(
                (Date.now() - cardStartedAt) / 1000
            );

            return Math.max(0, Math.min(elapsed, 7200));
        }

        // =========================================
        // 11. GỬI ĐÁNH GIÁ VỀ FLASK
        // =========================================

        async function saveMemoryStatus(newStatus) {
            if (isSaving) {
                return;
            }

            const card = getCurrentCard();

            if (!card || !card.item_id) {
                showMessage(
                    "Không xác định được Flashcard cần lưu.",
                    true
                );
                return;
            }

            if (!reviewUrl) {
                showMessage(
                    "Không tìm thấy địa chỉ API lưu tiến độ.",
                    true
                );
                return;
            }

            const durationSeconds = getDurationSeconds();

            setSavingState(true);
            showMessage("Đang lưu tiến độ học tập...");

            try {
                const headers = {
                    "Content-Type": "application/json"
                };

                if (csrfToken) {
                    headers["X-CSRFToken"] = csrfToken;
                }

                const response = await fetch(reviewUrl, {
                    method: "POST",
                    headers: headers,
                    credentials: "same-origin",
                    body: JSON.stringify({
                        item_id: card.item_id,
                        memory_status: newStatus,
                        duration_seconds: durationSeconds
                    })
                });

                const result = await response.json();

                if (!response.ok || !result.ok) {
                    throw new Error(
                        result.message ||
                        "Không thể lưu tiến độ học tập."
                    );
                }

                // Chỉ cập nhật trạng thái trên giao diện
                // sau khi server xác nhận lưu thành công.
                card.memory_status = result.memory_status;

                updateMemoryStatus(card);
                updateProgress();

                showMessage(
                    `Đã lưu: ${STATUS_LABELS[result.memory_status]}.`
                );

            } catch (error) {
                console.error(
                    "Lỗi lưu trạng thái ghi nhớ:",
                    error
                );

                showMessage(
                    error.message ||
                    "Có lỗi xảy ra khi lưu tiến độ.",
                    true
                );

            } finally {
                setSavingState(false);
                updateProgress();
            }
        }

        // =========================================
        // 12. THỐNG KÊ KẾT QUẢ PHIÊN HỌC
        // =========================================

        function showCompletion() {
            const rated = getRatedCount();

            const remembered = cards.filter(card => {
                return card.memory_status === "REMEMBERED";
            }).length;

            const learning = cards.filter(card => {
                return card.memory_status === "LEARNING";
            }).length;

            const forgot = cards.filter(card => {
                return card.memory_status === "NOT_REMEMBERED";
            }).length;

            // Tìm tổng số từ vẫn chưa nhớ trong toàn bộ bộ Flashcard.
            const remainingForgotten = allCards.filter(card => {
                return card.memory_status === "NOT_REMEMBERED";
            }).length;

            // Chỉ hiện nút ôn lại khi còn từ chưa nhớ.
            reviewForgottenButton.hidden = remainingForgotten === 0;

            reviewForgottenButton.textContent =
                `Ôn lại từ chưa nhớ (${remainingForgotten})`;

            // Cập nhật nội dung theo chế độ học.
            const completionDescription =
                document.getElementById("studyCompleteDescription");

            if (currentSessionMode === "FORGOTTEN") {
                completionDescription.textContent =
                    "Bạn đã ôn lại những từ từng đánh giá là chưa nhớ. " +
                    "Các từ vẫn chưa nhớ có thể tiếp tục được ôn tập.";
            } else {
                completionDescription.textContent =
                    "Bạn đã xem hết bộ Flashcard này. " +
                    "Mức độ ghi nhớ đã được lưu theo từng từ.";
            }

            // Đổi tên nút học lại theo phiên hiện tại.
            restartButton.textContent =
                currentSessionMode === "FORGOTTEN"
                    ? "Ôn lại lượt này"
                    : "Học lại bộ này";

            document.getElementById("completeRated").textContent =
                rated;

            document.getElementById("completeRemembered").textContent =
                remembered;

            document.getElementById("completeLearning").textContent =
                learning;

            document.getElementById("completeForgot").textContent =
                forgot;

            studyStage.hidden = true;
            navigation.hidden = true;
            ratingPanel.hidden = true;

            completeSection.hidden = false;

            completeSection.scrollIntoView({
                behavior: "smooth",
                block: "center"
            });
        }

        // =========================================
        // 13. HỌC LẠI BỘ FLASHCARD
        // =========================================

        function restartStudy() {
            currentIndex = 0;

            completeSection.hidden = true;

            studyStage.hidden = false;
            navigation.hidden = false;
            ratingPanel.hidden = false;

            renderCard();

            window.scrollTo({
                top: 0,
                behavior: "smooth"
            });
        }

        // =========================================
        // ÔN RIÊNG CÁC TỪ CHƯA NHỚ
        // =========================================

        function startForgottenReview() {

            // Lọc từ chưa nhớ từ danh sách gốc.
            const forgottenCards = allCards.filter(card => {
                return card.memory_status === "NOT_REMEMBERED";
            });

            // Không còn từ chưa nhớ.
            if (forgottenCards.length === 0) {
                reviewForgottenButton.hidden = true;
                return;
            }

            // Chuyển sang danh sách thẻ cần ôn.
            cards = forgottenCards;

            currentSessionMode = "FORGOTTEN";
            currentIndex = 0;

            // Đóng màn hình hoàn thành.
            completeSection.hidden = true;

            // Hiện lại giao diện học.
            studyStage.hidden = false;
            navigation.hidden = false;
            ratingPanel.hidden = false;

            // Hiển thị thẻ đầu tiên của nhóm chưa nhớ.
            renderCard();

            window.scrollTo({
                top: 0,
                behavior: "smooth"
            });
        }

        // =========================================
        // 14. ĐĂNG KÝ SỰ KIỆN
        // =========================================

        flashcardElement.addEventListener(
            "click",
            toggleFlip
        );

        flipButton.addEventListener(
            "click",
            toggleFlip
        );

        previousButton.addEventListener(
            "click",
            goToPreviousCard
        );

        nextButton.addEventListener(
            "click",
            goToNextCard
        );

        ratingButtons.forEach(button => {
            button.addEventListener("click", () => {
                const status = button.dataset.memoryStatus;

                saveMemoryStatus(status);
            });
        });

        restartButton.addEventListener(
            "click",
            restartStudy
        );

        reviewForgottenButton.addEventListener(
            "click",
            startForgottenReview
        );

        // =========================================
        // 15. HỖ TRỢ PHÍM TẮT
        // =========================================

        document.addEventListener("keydown", event => {
            const target = event.target;

            const isTyping =
                target instanceof HTMLInputElement ||
                target instanceof HTMLTextAreaElement ||
                target.isContentEditable;

            if (isTyping || isSaving || completeSection.hidden === false) {
                return;
            }

            if (event.key === "ArrowLeft") {
                event.preventDefault();
                goToPreviousCard();
            }

            if (event.key === "ArrowRight") {
                event.preventDefault();
                goToNextCard();
            }

            if (event.code === "Space") {
                if (target instanceof HTMLButtonElement) {
                    return;
                }

                event.preventDefault();
                toggleFlip();
            }
        });

        // =========================================
        // 16. KHỞI TẠO MÀN HÌNH HỌC
        // =========================================

        renderCard();

        console.log(
            `Flashcard Study initialized: ${cards.length} cards.`
        );
    });
})();
