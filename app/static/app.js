// Wires up the print button (kept in a file because the page blocks inline scripts).
document.addEventListener("DOMContentLoaded", () => {
    const button = document.getElementById("print-button");
    if (button) {
        button.addEventListener("click", () => window.print());
    }
});