// Photos picked or taken in the app: scaled down and re-encoded as JPEG before they are sent.

// Any image the browser can open (iPhone HEIC included), scaled down and re-encoded as JPEG.
export async function shrinkPhoto(file, maxPx = 1600) {
  const img = await createImageBitmap(file).catch(() => null);
  if (!img) throw new Error('Das Bild lässt sich nicht öffnen.');
  const scale = Math.min(1, maxPx / Math.max(img.width, img.height));
  const canvas = Object.assign(document.createElement('canvas'), { width: Math.round(img.width * scale), height: Math.round(img.height * scale) });
  canvas.getContext('2d').drawImage(img, 0, 0, canvas.width, canvas.height);
  return new Promise((resolve, reject) => canvas.toBlob(
    (b) => (b ? resolve(b) : reject(new Error('Das Bild lässt sich nicht umwandeln.'))), 'image/jpeg', 0.85));
}

export async function toBase64(blob) {
  const bytes = new Uint8Array(await blob.arrayBuffer());
  let s = '';
  for (let i = 0; i < bytes.length; i += 0x8000) s += String.fromCharCode(...bytes.subarray(i, i + 0x8000));
  return btoa(s);
}
