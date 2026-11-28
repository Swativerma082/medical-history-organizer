// Wires up the print button and moves focus to error messages.
// Kept in a file because the page's security policy blocks inline scripts.
document.addEventListener("DOMContentLoaded", () => {
    const button = document.getElementById("print-button");
    if (button) {
        button.addEventListener("click", () => window.print());
    }
    // Focus an error message so keyboard and screen-reader users do not miss it.
    const message = document.getElementById("form-message");
    if (message) {
        message.focus();
    }
});