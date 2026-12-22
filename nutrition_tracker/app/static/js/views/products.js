// Products (shared by all persons): scanning the barcode (Open Food Facts), photos of the package read
// by the model, generic foods with estimated values, typed in. Scanner and product form are shared with
// the Essensplaner (js/product-form.js, decision 0076); the add dialog opens them with a callback that
// gets the saved product, to enter it right away.
import { registerView } from '../core.js';
import { SOURCE_NOTE, kcalText, productListPage, setProductHooks } from '../product-form.js';
import { cached, copyOf } from '../store.js';

export { LOOKUP_MS, MODEL_MS, SOURCE_NOTE, kcalText, productForm, productLabel, productThumb, scanDialog, unknownProduct } from '../product-form.js';

setProductHooks({
  offlineProduct: (ean) => copyOf('products', []).find((p) => p.ean === ean) || null,
  saved: () => { cached('products').catch(() => {}); }, // the copy on the phone, for offline search
  deleteQuestion: (name) => `„${name}“ für alle löschen? Bereits Eingetragenes bleibt im Tagebuch.`,
});

// --- Products page (opened from Profil, decision 0040; the same page as the Essensplaner's, decision 0083) ---
registerView('prod', async () => productListPage({
  products: await cached('products'),
  intro: 'Produkte mit ihren Nährwerten, für alle in diesem Home Assistant. Änderungen wirken auf neue Einträge; das Tagebuch behält die Werte, mit denen eingetragen wurde.',
  note: (p) => `${kcalText(p)} · ${SOURCE_NOTE[p.source] || ''}`,
  empty: 'Noch keine eigenen Produkte. Scanne den Strichcode eines Produkts oder trage im Tagebuch etwas ein.',
}), 'profile');
