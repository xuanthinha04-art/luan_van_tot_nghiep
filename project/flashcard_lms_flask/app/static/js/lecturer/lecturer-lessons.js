
document.addEventListener("DOMContentLoaded", function () {

    // =========================================
    // 1. PUBLICATION PROGRESS BARS
    // =========================================

    function initializeProgressBars() {

        const progressTracks = document.querySelectorAll(
            ".lesson-publication-track[data-progress]"
        );

        progressTracks.forEach(function (track) {

            const progress = Number(track.dataset.progress);
            const bar = track.querySelector("i");

            if (!bar || !Number.isFinite(progress)) {
                return;
            }

            const percentage = Math.min(
                Math.max(progress, 0),
                100
            );

            bar.style.width = percentage + "%";

        });

    }

    // =========================================
    // 2. INSERT TAB IN VOCABULARY TEXTAREA
    // =========================================

    function initializeVocabularyTextarea() {

        const vocabularyTextarea = document.querySelector(
            'textarea[name="vocabulary_entries"]'
        );

        if (!vocabularyTextarea) {
            return;
        }

        vocabularyTextarea.addEventListener(
            "keydown",
            function (event) {

                if (
                    event.key === "Tab" &&
                    !event.shiftKey &&
                    !event.ctrlKey &&
                    !event.altKey &&
                    !event.metaKey
                ) {

                    // Ngăn trình duyệt chuyển focus
                    event.preventDefault();

                    const start = this.selectionStart;
                    const end = this.selectionEnd;

                    // Chèn ký tự Tab
                    this.setRangeText(
                        "\t",
                        start,
                        end,
                        "end"
                    );

                    this.dispatchEvent(
                        new Event("input", {
                            bubbles: true
                        })
                    );

                }

            }
        );

    }

    // =========================================
    // 3. OPEN / CLOSE DIALOG
    // =========================================

    function initializeDialogs() {

        // Mở Dialog
        document.querySelectorAll(
            "[data-open-dialog]"
        ).forEach(function (button) {

            button.addEventListener("click", function () {

                const dialogId = this.dataset.openDialog;

                const dialog = document.getElementById(
                    dialogId
                );

                if (dialog) {
                    dialog.showModal();
                }

            });

        });

        // Đóng Dialog
        document.querySelectorAll(
            "[data-close-dialog]"
        ).forEach(function (button) {

            button.addEventListener("click", function () {

                const dialog = this.closest("dialog");

                if (dialog) {
                    dialog.close();
                }

            });

        });

    }

    // =========================================
    // 4. ATTACH EXISTING FLASHCARD SET
    // =========================================

    function initializeAttachFlashcard() {

        const attachForm = document.getElementById(
            "attachLessonForm"
        );

        const attachDialog = document.getElementById(
            "attachLessonDialog"
        );

        if (!attachForm || !attachDialog) {
            return;
        }

        const urlTemplate = attachForm.dataset.urlTemplate;

        if (!urlTemplate) {
            return;
        }

        document.querySelectorAll(
            "[data-attach-lesson]"
        ).forEach(function (button) {

            button.addEventListener("click", function () {

                if (this.disabled) {
                    return;
                }

                const lessonId = this.dataset.attachLesson;

                // Cập nhật URL theo bài học được chọn
                attachForm.action = urlTemplate.replace(
                    "/0/attach-set",
                    "/" + lessonId + "/attach-set"
                );

                attachDialog.showModal();

            });

        });

    }

    // =========================================
    // 5. CREATE FLASHCARD SET FOR LESSON
    // =========================================

    function initializeCreateFlashcardSet() {

        const createSetDialog = document.getElementById(
            "createFlashcardSetDialog"
        );

        const createSetForm = document.getElementById(
            "createFlashcardSetForm"
        );

        if (!createSetDialog || !createSetForm) {
            return;
        }

        const urlTemplate = createSetForm.dataset.urlTemplate;

        if (!urlTemplate) {
            return;
        }

        document.querySelectorAll(
            "[data-create-set-lesson]"
        ).forEach(function (button) {

            button.addEventListener("click", function () {

                const lessonId = this.dataset.createSetLesson;

                // Cập nhật URL theo bài học được chọn
                createSetForm.action = urlTemplate.replace(
                    "/lessons/0/flashcard-sets/create",
                    "/lessons/" + lessonId + "/flashcard-sets/create"
                );

                createSetDialog.showModal();

            });

        });

    }

    // =========================================
    // 6. LESSON SEARCH / FILTER / SORT / PAGINATION
    // =========================================

    function initializeLessonTable() {

        const tableBody = document.getElementById(
            "lessonTableBody"
        );

        if (!tableBody) {
            return;
        }

        const allRows = Array.from(
            tableBody.querySelectorAll(".lesson-data-row")
        );

        const searchInput = document.getElementById(
            "lessonSearch"
        );

        const sortSelect = document.getElementById(
            "lessonSort"
        );

        const filterButtons = document.querySelectorAll(
            ".lesson-filter-button"
        );

        const noResult = document.getElementById(
            "lessonNoResult"
        );

        const resultCount = document.getElementById(
            "lessonResultCount"
        );

        const prevButton = document.getElementById(
            "lessonPrev"
        );

        const nextButton = document.getElementById(
            "lessonNext"
        );

        const pageNumber = document.getElementById(
            "lessonPageNumber"
        );

        const allCount = document.getElementById(
            "allCount"
        );

        const withCount = document.getElementById(
            "withCount"
        );

        const withoutCount = document.getElementById(
            "withoutCount"
        );

        if (
            !searchInput ||
            !sortSelect ||
            !noResult ||
            !resultCount ||
            !prevButton ||
            !nextButton ||
            !pageNumber
        ) {
            return;
        }

        const PAGE_SIZE = 6;

        let activeFilter = "all";

        let currentPage = 1;

        // -------------------------------------
        // COUNT LESSONS
        // -------------------------------------

        const withFlashcards = allRows.filter(
            row => row.dataset.hasFlashcards === "1"
        ).length;

        const withoutFlashcards =
            allRows.length - withFlashcards;

        if (allCount) {
            allCount.textContent = allRows.length;
        }

        if (withCount) {
            withCount.textContent = withFlashcards;
        }

        if (withoutCount) {
            withoutCount.textContent = withoutFlashcards;
        }

        // -------------------------------------
        // UPDATE TABLE
        // -------------------------------------

        function updateLessonTable() {

            const keyword = searchInput.value
                .trim()
                .toLocaleLowerCase("vi");

            let filteredRows = allRows.filter(function (row) {

                const name = row.dataset.lessonName || "";

                const hasFlashcards =
                    row.dataset.hasFlashcards === "1";

                const matchesSearch = name.includes(keyword);

                let matchesFilter = true;

                if (activeFilter === "with") {
                    matchesFilter = hasFlashcards;
                }

                if (activeFilter === "without") {
                    matchesFilter = !hasFlashcards;
                }

                return matchesSearch && matchesFilter;

            });

            // ---------------------------------
            // SORT
            // ---------------------------------

            const sortType = sortSelect.value;

            filteredRows.sort(function (a, b) {

                const orderA = Number(a.dataset.lessonOrder);

                const orderB = Number(b.dataset.lessonOrder);

                const nameA = a.dataset.lessonName || "";

                const nameB = b.dataset.lessonName || "";

                if (sortType === "order_desc") {
                    return orderB - orderA;
                }

                if (sortType === "name_asc") {
                    return nameA.localeCompare(nameB, "vi");
                }

                if (sortType === "name_desc") {
                    return nameB.localeCompare(nameA, "vi");
                }

                return orderA - orderB;

            });

            // ---------------------------------
            // PAGINATION
            // ---------------------------------

            const totalPages = Math.max(
                1,
                Math.ceil(filteredRows.length / PAGE_SIZE)
            );

            currentPage = Math.min(
                currentPage,
                totalPages
            );

            const start = (currentPage - 1) * PAGE_SIZE;

            const end = start + PAGE_SIZE;

            const visibleRows = filteredRows.slice(
                start,
                end
            );

            // ---------------------------------
            // DISPLAY ROWS
            // ---------------------------------

            allRows.forEach(function (row) {
                row.hidden = true;
            });

            visibleRows.forEach(function (row) {

                row.hidden = false;

                tableBody.appendChild(row);

            });

            // ---------------------------------
            // UPDATE TABLE INFORMATION
            // ---------------------------------

            noResult.hidden = filteredRows.length > 0;

            resultCount.textContent =
                `Hiển thị ${visibleRows.length} trong tổng số ${filteredRows.length} bài học`;

            pageNumber.textContent = currentPage;

            prevButton.disabled = currentPage <= 1;

            nextButton.disabled = currentPage >= totalPages;

        }

        // -------------------------------------
        // FILTER BUTTONS
        // -------------------------------------

        filterButtons.forEach(function (button) {

            button.addEventListener("click", function () {

                filterButtons.forEach(function (item) {
                    item.classList.remove("active");
                });

                this.classList.add("active");

                activeFilter = this.dataset.filter;

                currentPage = 1;

                updateLessonTable();

            });

        });

        // -------------------------------------
        // SEARCH
        // -------------------------------------

        searchInput.addEventListener("input", function () {

            currentPage = 1;

            updateLessonTable();

        });

        // -------------------------------------
        // SORT
        // -------------------------------------

        sortSelect.addEventListener("change", function () {

            currentPage = 1;

            updateLessonTable();

        });

        // -------------------------------------
        // PREVIOUS PAGE
        // -------------------------------------

        prevButton.addEventListener("click", function () {

            if (currentPage > 1) {

                currentPage--;

                updateLessonTable();

            }

        });

        // -------------------------------------
        // NEXT PAGE
        // -------------------------------------

        nextButton.addEventListener("click", function () {

            currentPage++;

            updateLessonTable();

        });


        // Initialize table
        updateLessonTable();

    }

    // =========================================
    // 7. INITIALIZE ALL FEATURES
    // =========================================

    initializeProgressBars();

    initializeVocabularyTextarea();

    initializeDialogs();

    initializeAttachFlashcard();

    initializeCreateFlashcardSet();

    initializeLessonTable();

});
