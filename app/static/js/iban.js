// Compute the IBAN from the Czech account number (contact form: bank_*,
// supplier profile: sp_bank_*).
function czToIban(prefix, number, code) {
  if (!number || !code) return '';
  const bban = code.padStart(4, '0') + (prefix || '').padStart(6, '0') + number.padStart(10, '0');
  const check = 98n - (BigInt(bban + '123500') % 97n);
  return 'CZ' + String(check).padStart(2, '0') + bban;
}
["", "sp_"].forEach((p) => {
  const field = (name) => document.getElementById(p + "bank_" + name);
  if (!field("iban")) return;
  function updateIban() {
    const prefix = field("prefix").value.trim();
    const number = field("number").value.trim();
    const code   = field("code").value.trim();
    if (number && code && /^\d+$/.test(number) && /^\d{4}$/.test(code)) {
      field("iban").value = czToIban(prefix, number, code);
    }
  }
  ["prefix", "number", "code"].forEach((n) => field(n).addEventListener("blur", updateIban));
});
