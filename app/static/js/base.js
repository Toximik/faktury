document.addEventListener("click", (e) => {
  const btn = e.target.closest(".kebab-btn");
  // The date-picker calendar is appended to <body>, so clicks in it count
  // as inside the menu that holds its input.
  const insideMenu = e.target.closest(".kebab-menu, .flatpickr-calendar");
  if (insideMenu && !btn) return;
  document.querySelectorAll(".kebab-menu").forEach((menu) => {
    if (btn && menu === btn.nextElementSibling) menu.classList.toggle("hidden");
    else menu.classList.add("hidden");
  });
});
document.addEventListener("keydown", (e) => {
  if (e.key === "Escape")
    document.querySelectorAll(".kebab-menu").forEach((m) => m.classList.add("hidden"));
});

// Hamburger menu (below lg)
const navToggle = document.getElementById("nav-toggle");
if (navToggle) {
  navToggle.addEventListener("click", () => {
    const panel = document.getElementById("nav-mobile");
    const open = panel.classList.toggle("hidden") === false;
    navToggle.setAttribute("aria-expanded", String(open));
  });
}

// Declarative handlers, so the CSP can forbid inline scripts:
//   <form data-confirm="Question?">  asks before submitting
//   <select data-autosubmit>         submits its form on change
document.addEventListener("submit", (e) => {
  const question = e.target.dataset.confirm;
  if (question && !window.confirm(question)) e.preventDefault();
});
document.addEventListener("change", (e) => {
  if (e.target.matches("[data-autosubmit]")) e.target.form.submit();
});
