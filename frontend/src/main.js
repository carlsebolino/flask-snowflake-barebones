import * as bootstrap from "bootstrap";

import "./styles/main.scss";

const THEME_KEY = "flask-starter-theme";
const LIGHT_THEME = "grundfos-light";
const DARK_THEME = "grundfos-dark";

function preferredTheme() {
  const savedTheme = window.localStorage.getItem(THEME_KEY);
  if ([LIGHT_THEME, DARK_THEME].includes(savedTheme)) {
    return savedTheme;
  }

  return window.matchMedia("(prefers-color-scheme: dark)").matches ? DARK_THEME : LIGHT_THEME;
}

function applyTheme(theme) {
  const toggle = document.querySelector("[data-theme-toggle]");
  const isDark = theme === DARK_THEME;

  document.documentElement.dataset.bsTheme = theme;
  if (toggle) {
    toggle.textContent = isDark ? "Light theme" : "Dark theme";
    toggle.setAttribute("aria-pressed", String(isDark));
  }
}

function initializeTheme() {
  const toggle = document.querySelector("[data-theme-toggle]");
  applyTheme(preferredTheme());

  toggle?.addEventListener("click", () => {
    const nextTheme =
      document.documentElement.dataset.bsTheme === DARK_THEME ? LIGHT_THEME : DARK_THEME;
    window.localStorage.setItem(THEME_KEY, nextTheme);
    applyTheme(nextTheme);
  });
}

function initializeBootstrap() {
  document.querySelectorAll('[data-bs-toggle="tooltip"]').forEach((element) => {
    bootstrap.Tooltip.getOrCreateInstance(element);
  });
}

initializeTheme();
initializeBootstrap();
