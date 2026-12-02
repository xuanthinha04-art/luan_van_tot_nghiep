/* =========================================
   XÁC NHẬN TRƯỚC KHI KHÓA HOẶC MỞ KHÓA
   TÀI KHOẢN NGƯỜI DÙNG
========================================= */

document.addEventListener("DOMContentLoaded", function () {
    // Xác nhận trước khi khóa hoặc mở khóa tài khoản
    const actionForms = document.querySelectorAll("form[data-confirm]");

    actionForms.forEach(function (form) {
        form.addEventListener("submit", function (event) {
            if (!window.confirm(form.dataset.confirm)) {
                event.preventDefault();
            }
        });
    });

    // Tự động ẩn thông báo sau 3 giây
    const messages = document.querySelectorAll(".admin-flash");

    messages.forEach(function (message) {
        const closeButton = message.querySelector(".admin-flash-close");

        function hideMessage() {
            message.classList.add("is-hiding");

            setTimeout(function () {
                message.remove();
            }, 300);
        }

        setTimeout(hideMessage, 3000);

        if (closeButton) {
            closeButton.addEventListener("click", hideMessage);
        }
    });
});