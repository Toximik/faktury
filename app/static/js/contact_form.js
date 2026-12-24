// ── ARES autofill (name / address / DIČ from the Czech business register) ──
const aresBtn = document.getElementById('ares-btn');
const aresMsg = document.getElementById('ares-msg');
function showAresMsg(text, ok) {
  aresMsg.textContent = text;
  aresMsg.className = 'mt-1 text-xs ' + (ok ? 'text-green-600' : 'text-red-600');
}
aresBtn.addEventListener('click', async () => {
  const ico = document.getElementById('ic').value.trim();
  if (!/^\d{8}$/.test(ico)) { showAresMsg('Zadejte 8místné IČO.', false); return; }
  aresBtn.disabled = true;
  showAresMsg('Načítám z ARES…', true);
  try {
    const res = await fetch(`/api/contacts/ares/${ico}`, { headers: { 'Accept': 'application/json' } });
    const data = await res.json().catch(() => ({}));
    if (!res.ok) { showAresMsg(data.detail || 'Načtení selhalo.', false); return; }
    if (data.name)    document.getElementById('name').value = data.name;
    if (data.address) document.getElementById('address').value = data.address;
    document.getElementById('dic').value = data.dic || '';
    showAresMsg('Údaje načteny z ARES.', true);
  } catch (e) {
    showAresMsg('Síťová chyba při dotazu na ARES.', false);
  } finally {
    aresBtn.disabled = false;
  }
});
