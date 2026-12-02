document.addEventListener("DOMContentLoaded", () => {
    const root = document.getElementById("flashcardStudy");
    const dataNode = document.getElementById("flashcardData");
    if (!root || !dataNode) return;

    let cards;
    try {
        cards = JSON.parse(dataNode.textContent || "[]");
    } catch (_error) {
        return;
    }
    if (!Array.isArray(cards) || cards.length === 0) return;

    const reviewUrl = root.dataset.reviewUrl;
    const csrfToken = document.querySelector('meta[name="csrf-token"]')?.content || "";
    const flashcard = document.getElementById("flashcard");
    const flipButton = document.getElementById("flipButton");
    const termNode = document.getElementById("cardTerm");
    const meaningNode = document.getElementById("cardMeaning");
    const exampleNode = document.getElementById("cardExample");
    const statusNode = document.getElementById("currentMemoryStatus");
    const positionNode = document.getElementById("cardPosition");
    const ratedNode = document.getElementById("ratedPosition");
    const progressBar = document.getElementById("studyProgressBar");
    const previousButton = document.getElementById("previousButton");
    const nextButton = document.getElementById("nextButton");
    const ratingButtons = Array.from(document.querySelectorAll("[data-memory-status]"));
    const saveMessage = document.getElementById("saveMessage");
    const stage = document.getElementById("studyCardStage");
    const navigation = document.querySelector(".study-navigation");
    const ratingPanel = document.querySelector(".study-rating-panel");
    const completePanel = document.getElementById("studyComplete");

    const labels = {
        NEW: "Chưa đánh giá",
        NOT_REMEMBERED: "Chưa nhớ",
        LEARNING: "Đang học",
        REMEMBERED: "Đã nhớ"
    };
    let currentIndex = 0;
    let cardStartedAt = Date.now();
    let busy = false;

    function ratedCount() {
        return cards.filter(card => card.memory_status !== "NEW").length;
    }

    function updateHeader() {
        const current = Math.min(currentIndex + 1, cards.length);
        positionNode.textContent = `Thẻ ${current} / ${cards.length}`;
        ratedNode.textContent = `Đã tự đánh giá ${ratedCount()} / ${cards.length}`;
        progressBar.style.width = `${(currentIndex / cards.length) * 100}%`;
    }

    function renderCard() {
        const card = cards[currentIndex];
        if (!card) {
            showComplete();
            return;
        }

        flashcard.classList.remove("is-flipped");
        flashcard.setAttribute("aria-pressed", "false");
        flashcard.setAttribute("aria-label", `Lật thẻ: ${card.term}`);
        flashcard.querySelector(".study-card-front").setAttribute("aria-hidden", "false");
        flashcard.querySelector(".study-card-back").setAttribute("aria-hidden", "true");

        termNode.textContent = card.term || "";
        meaningNode.textContent = card.meaning || "";
        exampleNode.textContent = card.example ? `Ví dụ: ${card.example}` : "";
        statusNode.textContent = `Trạng thái hiện tại: ${labels[card.memory_status] || labels.NEW}`;

        previousButton.disabled = currentIndex === 0;
        nextButton.textContent = currentIndex === cards.length - 1 ? "Hoàn thành →" : "Tiếp theo →";

        ratingButtons.forEach(button => {
            button.disabled = false;
            button.classList.toggle(
                "selected",
                button.dataset.memoryStatus === card.memory_status
            );
        });

        saveMessage.textContent = "";
        saveMessage.classList.remove("error");
        cardStartedAt = Date.now();
        updateHeader();
    }

    function flipCard() {
        const flipped = flashcard.classList.toggle("is-flipped");
        flashcard.setAttribute("aria-pressed", String(flipped));
        flashcard.querySelector(".study-card-front").setAttribute("aria-hidden", String(flipped));
        flashcard.querySelector(".study-card-back").setAttribute("aria-hidden", String(!flipped));
    }

    function moveNext() {
        if (currentIndex < cards.length - 1) {
            currentIndex += 1;
            renderCard();
        } else {
            showComplete();
        }
    }

    function movePrevious() {
        if (currentIndex > 0) {
            currentIndex -= 1;
            renderCard();
        }
    }

    function showComplete() {
        stage.hidden = true;
        navigation.hidden = true;
        ratingPanel.hidden = true;
        completePanel.hidden = false;

        const rated = cards.filter(card => card.memory_status !== "NEW");
        document.getElementById("completeRated").textContent = rated.length;
        document.getElementById("completeRemembered").textContent =
            rated.filter(card => card.memory_status === "REMEMBERED").length;
        document.getElementById("completeLearning").textContent =
            rated.filter(card => card.memory_status === "LEARNING").length;
        document.getElementById("completeForgot").textContent =
            rated.filter(card => card.memory_status === "NOT_REMEMBERED").length;
        progressBar.style.width = "100%";
        positionNode.textContent = `Hoàn thành ${cards.length} / ${cards.length} thẻ`;
        ratedNode.textContent = `Đã tự đánh giá ${rated.length} / ${cards.length}`;
    }

    async function rateCard(memoryStatus) {
        if (busy) return;
        const card = cards[currentIndex];
        busy = true;
        ratingButtons.forEach(button => button.disabled = true);
        saveMessage.textContent = "Đang lưu tiến độ...";
        saveMessage.classList.remove("error");

        const durationSeconds = Math.max(
            0,
            Math.min(7200, Math.round((Date.now() - cardStartedAt) / 1000))
        );

        try {
            const response = await fetch(reviewUrl, {
                method: "POST",
                credentials: "same-origin",
                headers: {
                    "Content-Type": "application/json",
                    "X-CSRFToken": csrfToken
                },
                body: JSON.stringify({
                    item_id: card.item_id,
                    memory_status: memoryStatus,
                    duration_seconds: durationSeconds
                })
            });

            const result = await response.json();
            if (!response.ok || !result.ok) {
                throw new Error(result.message || "Không thể lưu tiến độ.");
            }

            card.memory_status = result.memory_status;
            statusNode.textContent = `Đã lưu: ${labels[result.memory_status]}`;
            saveMessage.textContent = "Đã lưu tiến độ học tập.";
            updateHeader();

            // Chuyển thẻ sau khi máy chủ xác nhận đã lưu thành công.
            window.setTimeout(() => {
                busy = false;
                moveNext();
            }, 350);
        } catch (error) {
            busy = false;
            ratingButtons.forEach(button => button.disabled = false);
            saveMessage.textContent = error.message || "Có lỗi xảy ra khi lưu tiến độ.";
            saveMessage.classList.add("error");
        }
    }

    flashcard.addEventListener("click", flipCard);
    flipButton.addEventListener("click", flipCard);
    previousButton.addEventListener("click", movePrevious);
    nextButton.addEventListener("click", moveNext);
    ratingButtons.forEach(button => {
        button.addEventListener("click", () => rateCard(button.dataset.memoryStatus));
    });
    document.getElementById("restartButton").addEventListener("click", () => {
        currentIndex = 0;
        stage.hidden = false;
        navigation.hidden = false;
        ratingPanel.hidden = false;
        completePanel.hidden = true;
        renderCard();
    });

    document.addEventListener("keydown", event => {
        const tag = event.target?.tagName?.toLowerCase();
        if (tag === "input" || tag === "textarea" || event.altKey || event.ctrlKey || event.metaKey) return;

        if (event.code === "Space") {
            event.preventDefault();
            flipCard();
        } else if (event.key === "ArrowRight") {
            moveNext();
        } else if (event.key === "ArrowLeft") {
            movePrevious();
        }
    });

    renderCard();
});
