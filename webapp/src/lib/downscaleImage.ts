const MAX_BYTES = 10 * 1024 * 1024

/** Shrinks an image whose longest side exceeds maxSide, or re-encodes it when over the 10 MB upload cap
 *  (webp, jpeg fallback); otherwise returns the same file. If the browser can't decode it (the Android
 *  Telegram WebView runs out of memory on big camera photos) a file within the cap goes up untouched:
 *  the server checks the real format from its bytes. */
export async function downscaleImage(file: File, maxSide = 4096): Promise<File> {
  try {
    return await shrink(file, maxSide)
  } catch (e) {
    if (file.size <= MAX_BYTES) return file
    throw e
  }
}

async function shrink(file: File, maxSide: number): Promise<File> {
  const bmp = await createImageBitmap(file)
  const k = Math.min(1, maxSide / Math.max(bmp.width, bmp.height))
  if (k === 1 && file.size <= MAX_BYTES) {
    bmp.close()
    return file
  }
  const canvas = document.createElement('canvas')
  canvas.width = Math.round(bmp.width * k)
  canvas.height = Math.round(bmp.height * k)
  canvas.getContext('2d')!.drawImage(bmp, 0, 0, canvas.width, canvas.height)
  bmp.close()
  const toBlob = (type: string) => new Promise<Blob | null>((r) => canvas.toBlob(r, type, 0.9))
  let blob = await toBlob('image/webp')
  if (!blob || blob.type !== 'image/webp') blob = await toBlob('image/jpeg')
  if (!blob) return file
  const ext = blob.type === 'image/webp' ? 'webp' : 'jpg'
  return new File([blob], file.name.replace(/\.[^.]+$/, '') + '.' + ext, { type: blob.type })
}
