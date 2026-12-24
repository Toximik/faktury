"use strict";

// ── Helpers ────────────────────────────────────────────────────────────────

const tbody   = document.getElementById("items-body");
const addBtn  = document.getElementById("add-row-btn");
const totalEl = document.getElementById("grand-total");
const errEl   = document.getElementById("form-error");
const form    = document.getElementById("invoice-form");
const invoiceId    = form.dataset.invoiceId    || null;
const creditNoteOf = form.dataset.creditNoteOf || null;  // dobropis mode: id of the corrected invoice
const initialItems = form.dataset.initialItems ? JSON.parse(form.dataset.initialItems) : null;

/** Format a number as Czech decimal: 1234.5 → "1 234,50" */
function fmtCZK(n) {
  const fixed = n.toFixed(2);
  const [int, dec] = fixed.split(".");
  // Add non-breaking space every 3 digits from the right
  const grouped = int.replace(/\B(?=(\d{3})+(?!\d))/g, "\u00a0");
  return `${grouped},${dec}`;
}

/** Recompute all row totals and the grand total footer. */
function recalculate() {
  let grand = 0;
  tbody.querySelectorAll("tr").forEach(row => {
    const qty      = parseFloat(row.querySelector(".inp-qty").value)      || 0;
    const price    = parseFloat(row.querySelector(".inp-price").value)    || 0;
    const subtotal = Math.round(qty * price * 100) / 100;
    grand += subtotal;
    row.querySelector(".cell-total").textContent = fmtCZK(subtotal);
  });
  totalEl.textContent = fmtCZK(grand);
}

/** Build a new table row <tr> with input cells, optionally pre-filled. */
function buildRow(data = null) {
  const tr = document.createElement("tr");
  tr.className = "border-b border-gray-100 align-top";
  tr.innerHTML = `
    <td class="py-2 pr-2">
      <input type="text" placeholder="Popis služby / zboží…" required
             class="inp-desc w-full border border-gray-200 rounded px-2 py-1 text-sm
                    focus:outline-none focus:ring-1 focus:ring-blue-400">
    </td>
    <td class="py-2 pl-1 pr-1" data-label="Množství">
      <input type="number" min="0.01" step="0.01" required
             class="inp-qty w-full border border-gray-200 rounded px-2 py-1 text-sm
                    text-right focus:outline-none focus:ring-1 focus:ring-blue-400">
    </td>
    <td class="py-2 pl-2 pr-1" data-label="Jedn.">
      <input type="text" placeholder="ks"
             class="inp-unit w-full border border-gray-200 rounded px-2 py-1 text-sm
                    focus:outline-none focus:ring-1 focus:ring-blue-400">
    </td>
    <td class="py-2 pl-1 pr-1" data-label="Jedn. cena">
      <input type="number"
             ${creditNoteOf ? 'max="-0.01"' : 'min="0"'} step="0.01"
             placeholder="${creditNoteOf ? '-0,00' : '0,00'}" required
             class="inp-price w-full border border-gray-200 rounded px-2 py-1 text-sm
                    text-right focus:outline-none focus:ring-1 focus:ring-blue-400">
    </td>
    <td class="py-2 pl-2 text-right font-semibold text-gray-700 cell-total whitespace-nowrap" data-label="Celkem">
      0,00
    </td>
    <td class="py-2 pl-2 text-center">
      <button type="button"
              class="btn-remove text-gray-300 hover:text-red-500 text-2xl sm:text-lg leading-none px-2 sm:px-0
                     transition-colors focus:outline-none"
              title="Odebrat řádek">
        &times;
      </button>
    </td>
  `;
  // Values are set as properties, never as HTML, so they cannot inject markup.
  tr.querySelector(".inp-desc").value  = data ? data.description : "";
  tr.querySelector(".inp-qty").value   = data ? data.quantity : 1;
  tr.querySelector(".inp-unit").value  = data ? data.unit : "ks";
  tr.querySelector(".inp-price").value = data ? data.unit_price : "";
  // Wire up events
  tr.querySelectorAll(".inp-qty, .inp-price").forEach(el =>
    el.addEventListener("input", recalculate)
  );
  tr.querySelector(".btn-remove").addEventListener("click", () => {
    if (tbody.querySelectorAll("tr").length > 1) {
      tr.remove();
      recalculate();
    }
  });
  return tr;
}

/** Serialise the items table to an array suitable for the API. */
function collectItems() {
  const items = [];
  let valid = true;
  tbody.querySelectorAll("tr").forEach(row => {
    const desc  = row.querySelector(".inp-desc").value.trim();
    const qty   = parseFloat(row.querySelector(".inp-qty").value);
    const unit  = row.querySelector(".inp-unit").value.trim() || "ks";
    const price = parseFloat(row.querySelector(".inp-price").value);
    if (!desc || isNaN(qty) || isNaN(price)) { valid = false; return; }
    items.push({
      description: desc,
      quantity:    qty,
      unit:        unit,
      unit_price:  price,
      vat_rate:    0,   // Neplátce DPH – always 0; field kept for future VAT support
    });
  });
  return valid ? items : null;
}

// ── Initialise ────────────────────────────────────────────────────────────

addBtn.addEventListener("click", () => {
  tbody.appendChild(buildRow());
});

// Pre-populate rows from existing invoice items when editing, otherwise one blank row
if (initialItems && initialItems.length > 0) {
  initialItems.forEach(item => { tbody.appendChild(buildRow(item)); });
  recalculate();
} else {
  tbody.appendChild(buildRow());
}

// ── Splatnost (days) → derived due date ────────────────────────────────────
// The user enters a number of days; the actual due date is issue date + days.
// We show it as "Vychází na D. M. YYYY." and keep the hidden date_due input
// (which the API stores) in sync. Selecting a client prefills the day count
// from that client's saved term (data-due-days).

const contactSel = document.getElementById("contact_id");  // absent in dobropis mode
const issuedInp  = document.getElementById("date_issued");
const daysInp    = document.getElementById("due_days");
const dueHidden  = document.getElementById("date_due");
const dueHint    = document.getElementById("due_hint");

/** Return the due Date (issue date + N days), or null if inputs are incomplete. */
function computeDueDate() {
  const days = parseInt(daysInp.value, 10);
  if (!issuedInp.value || isNaN(days) || days < 1) return null;
  const [y, m, d] = issuedInp.value.split("-").map(Number);
  return new Date(Date.UTC(y, m - 1, d + days));
}

/** Refresh the hidden date_due value and the "Vychází na …" hint. */
function refreshDueDate() {
  const due = computeDueDate();
  if (!due) { dueHidden.value = ""; dueHint.textContent = ""; return; }
  dueHidden.value = due.toISOString().slice(0, 10);
  dueHint.textContent =
    `Vychází na ${due.getUTCDate()}. ${due.getUTCMonth() + 1}. ${due.getUTCFullYear()}.`;
}

// Prefill the day count from the selected client's saved term.
if (contactSel) {
  contactSel.addEventListener("change", () => {
    const opt = contactSel.options[contactSel.selectedIndex];
    const days = opt ? parseInt(opt.dataset.dueDays, 10) : NaN;
    if (!isNaN(days)) daysInp.value = days;
    refreshDueDate();
  });
}
issuedInp.addEventListener("change", refreshDueDate);
daysInp.addEventListener("input", refreshDueDate);
refreshDueDate();   // initial hint on page load

// ── Form submission ───────────────────────────────────────────────────────

document.getElementById("invoice-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  errEl.classList.add("hidden");

  const items = collectItems();
  if (!items || items.length === 0) {
    errEl.textContent = "Přidejte alespoň jednu položku s popisem a cenou.";
    errEl.classList.remove("hidden");
    return;
  }

  refreshDueDate();   // ensure date_due reflects the current day count

  let payload;
  if (creditNoteOf) {
    // Dobropis: contact, currency and payment method are inherited from the
    // corrected invoice server-side; the number always comes from its series.
    payload = {
      date_issued: document.getElementById("date_issued").value,
      date_due:    document.getElementById("date_due").value,
      notes:       document.getElementById("notes").value.trim() || null,
      items:       items,
    };
  } else {
    payload = {
      contact_id:     parseInt(document.getElementById("contact_id").value, 10),
      date_issued:    document.getElementById("date_issued").value,
      date_due:       document.getElementById("date_due").value,
      currency:       document.getElementById("currency").value,
      payment_method: document.getElementById("payment_method").value,
      notes:          document.getElementById("notes").value.trim() || null,
      items:          items,
    };
    // Invoice number is editable only when creating (the field has a name only then).
    const vsField = document.getElementById("variable_symbol");
    if (!invoiceId && vsField && vsField.name) {
      payload.variable_symbol = vsField.value.trim() || null;
    }
  }

  // POST to create (invoice or dobropis), PATCH to update
  const url    = creditNoteOf ? `/invoices/${creditNoteOf}/credit-note`
               : invoiceId    ? `/invoices/${invoiceId}` : "/invoices";
  const method = invoiceId ? "PATCH" : "POST";

  // The API endpoint uses Bearer auth via the HttpOnly cookie
  // which is sent automatically by the browser – no manual token handling needed.
  try {
    const res = await fetch(url, {
      method,
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });

    if (res.ok) {
      // Redirect to detail page (dashboard for a new invoice,
      // the created dobropis's detail in credit-note mode)
      const data = await res.json().catch(() => ({}));
      window.location.href = creditNoteOf ? `/faktury/${data.id}`
                           : invoiceId    ? `/faktury/${invoiceId}` : "/";
    } else {
      const data = await res.json().catch(() => ({}));
      const detail = data.detail ?? `Chyba serveru (${res.status}).`;
      // detail can be a string (our HTTPException) or a Pydantic validation array
      errEl.textContent = Array.isArray(detail)
        ? detail.map(d => d.msg).join(", ")
        : String(detail);
      errEl.classList.remove("hidden");
    }
  } catch (err) {
    errEl.textContent = "Síťová chyba. Zkontrolujte připojení.";
    errEl.classList.remove("hidden");
  }
});
