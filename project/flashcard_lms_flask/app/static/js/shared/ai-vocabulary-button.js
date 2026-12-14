
document.addEventListener("DOMContentLoaded", function () {
    "use strict";

    // Tìm tất cả nút AI trên trang.
    const widgets = document.querySelectorAll(
        "[data-ai-set-widget]"
    );

    widgets.forEach(function (widget) {
        const openButton = widget.querySelector(
            "[data-ai-set-open]"
        );

        const dialog = widget.querySelector(
            "[data-ai-set-dialog]"
        );

        const closeButtons = widget.querySelectorAll(
            "[data-ai-set-close]"
        );

        if (!openButton || !dialog) {
            return;
        }

        // Mở hộp thoại.
        openButton.addEventListener("click", function () {
            if (typeof dialog.showModal === "function") {
                dialog.showModal();
            }
        });

        // Đóng hộp thoại.
        closeButtons.forEach(function (button) {
            button.addEventListener("click", function () {
                dialog.close();
            });
        });

        // Nhấn bên ngoài hộp thoại để đóng.
        dialog.addEventListener("click", function (event) {
            if (event.target === dialog) {
                dialog.close();
            }
        });
    });
});
