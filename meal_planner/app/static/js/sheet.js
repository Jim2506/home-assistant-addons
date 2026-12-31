// An action that waits for the server and then opens a sheet: still the sheet it was tapped in? Closed meanwhile
// (✕, Escape, the back gesture) or replaced by another one, it stays as the person left it (BUG-095, 170, 172).
// A sheet drawn again counts as the same one when its first element has the same data-sheet, e.g. the recipe with
// its new rating or the next step of the cooking mode.
const openSheet = () => {
  const first = document.querySelector('#dlg[open] > :first-child');
  return first?.dataset.sheet ?? first; // null: none is open
};

// Called at the tap, before anything is awaited; the function it returns says whether nothing has changed since.
export function sheetWatch() {
  const tapped = openSheet();
  return () => openSheet() === tapped;
}
