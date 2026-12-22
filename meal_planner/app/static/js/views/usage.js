// KI-Nutzung (decision 0051): every Claude call with its tokens and its cost at list price, and totals per
// month. The same page in both add-ons (decision 0083), byte-identical (tests/test_shared.py): each app
// registers it as a subpage of its tab (the Essensplaner's ⋮ "Mehr" on Sammlungen, the tracker's Profil).
import { api } from '../api.js';
import { html } from '../format.js';
import { icon } from '../icons.js';
const PURPOSES = {
  recipe: 'Rezept-Import', facts: 'Zeiten und Nährwerte', ingredients: 'Zutatenwerte',
  product: 'Packungsfoto', barcode: 'Strichcode-Foto', food: 'Lebensmittel geschätzt',
  tidy: 'Zutaten aufgeräumt', categories: 'Kategorien zugeordnet',
};

const count = (n) => Math.round(n).toLocaleString('de-DE');
const decimal = (v, digits) => v.toLocaleString('de-DE', { minimumFractionDigits: digits, maximumFractionDigits: digits });
const dollars = (c) => (c == null ? 'Preis unbekannt' : `${decimal(c, 2)} $`);
const cents = (c) => (c == null ? 'Preis unbekannt' : `${decimal(c * 100, 2)} ¢`);
const model = (m) => m.replace(/^claude-/, '');
const monthName = (m) => new Date(`${m}-01T12:00`).toLocaleDateString('de-DE', { month: 'long', year: 'numeric' });
const when = (at) => new Date(at).toLocaleString('de-DE', { day: 'numeric', month: 'numeric', hour: '2-digit', minute: '2-digit' });

export async function usagePage() {
  const u = await api('claude/usage');
  return html`
    <div class="hd"><button class="icon-btn" data-act="back" title="Zurück" aria-label="Zurück">${icon('back')}</button><h2>KI-Nutzung</h2></div>
    <p class="row mut small-print">Jeder Aufruf von Claude mit seinen Tokens. Die Kosten sind zum Listenpreis von Anthropic geschätzt;
      was wirklich abgerechnet wird, steht in der Anthropic Console.
      Modelle: ${model(u.models.main)}, für einfache Aufgaben ${model(u.models.simple)}.</p>
    ${Object.entries(u.models.replaced).map(([gone, used]) => html`<div class="off" role="alert">${icon('alert')}<span>Das eingestellte
      Modell ${gone} gibt es bei Anthropic nicht (mehr). Bis zum nächsten Neustart wird ${used} verwendet. Bitte in der
      Add-on-Konfiguration das Feld leeren oder ein anderes Modell eintragen.</span></div>`)}
    <h4>Pro Monat</h4>
    ${u.months.length ? html`<div class="list">${u.months.map((m) => html`
      <div class="row"><span>${monthName(m.month)}<small class="note">${count(m.calls)} ${m.calls === 1 ? 'Aufruf' : 'Aufrufe'} ·
        ${count(m.input_tokens)} Tokens Eingabe, ${count(m.output_tokens)} Ausgabe</small></span>
        <span class="q">${dollars(m.cost)}${m.priced || m.cost == null ? '' : ' +'}</span></div>`)}</div>`
    : html`<p class="empty">Noch keine Aufrufe.</p>`}
    ${u.calls.length ? html`
      <h4>Letzte Aufrufe</h4>
      <div class="list">${u.calls.map((c) => html`
        <div class="row"><span>${PURPOSES[c.purpose] || c.purpose}<small class="note">${when(c.at)} · ${model(c.model)}
          · ${count(c.input_tokens)} + ${count(c.output_tokens)} Tokens${c.ok ? '' : ' · ohne Ergebnis'}</small></span>
          <span class="q">${cents(c.cost)}</span></div>`)}</div>` : ''}`;
}
