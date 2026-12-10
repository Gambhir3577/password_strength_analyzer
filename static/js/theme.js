(() => {
    "use strict";

    const STORAGE_KEY = "ciphervault_theme";
    const root = document.documentElement;

    function applyTheme(theme) {
        const resolved = theme === "light" ? "light" : "dark";
        root.setAttribute("data-theme", resolved);
        const btn = document.getElementById("theme-toggle-btn");
        if (btn) {
            const nextLabel = resolved === "light" ? "Dark Mode" : "Light Mode";
            const icon = resolved === "light" ? "☾" : "☀";
            btn.textContent = `${icon} ${nextLabel}`;
            btn.setAttribute("aria-pressed", resolved === "light" ? "true" : "false");
            btn.setAttribute("aria-label", `Switch to ${nextLabel}`);
        }
    }

    const saved = localStorage.getItem(STORAGE_KEY) || "dark";
    applyTheme(saved);

    document.addEventListener("DOMContentLoaded", () => {
        applyTheme(localStorage.getItem(STORAGE_KEY) || "dark");
        const btn = document.getElementById("theme-toggle-btn");
        if (btn) {
            btn.addEventListener("click", () => {
                const current = root.getAttribute("data-theme") === "light" ? "light" : "dark";
                const next = current === "light" ? "dark" : "light";
                localStorage.setItem(STORAGE_KEY, next);
                applyTheme(next);
            });
        }
    });
})();
