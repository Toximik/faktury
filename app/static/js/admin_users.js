// Show the new-user fields only when "create new user" is the import target.
(function () {
  const sel = document.getElementById("import_target");
  const fields = document.getElementById("new_user_fields");
  function sync() { fields.style.display = sel.value === "__new__" ? "" : "none"; }
  if (sel && fields) { sel.addEventListener("change", sync); sync(); }
})();
