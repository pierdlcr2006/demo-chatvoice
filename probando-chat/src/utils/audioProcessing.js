/**
 * Utilidades para procesamiento de audio
 * - Conversión Float32 → PCM Int16
 * - Concatenación de buffers
 */

/**
 * Convierte audio Float32Array a PCM Int16 (ArrayBuffer)
 * @param {Float32Array} float32Array - Audio en formato Float32 (-1.0 a 1.0)
 * @returns {ArrayBuffer} Audio en formato PCM Int16
 */
export function float32ToPCM16(float32Array) {
  const buffer = new ArrayBuffer(float32Array.length * 2)
  const view = new DataView(buffer)
  
  for (let i = 0; i < float32Array.length; i++) {
    // Convertir de Float32 (-1.0 a 1.0) a Int16 (-32768 a 32767)
    let sample = float32Array[i]
    
    // Clampear valores fuera de rango
    sample = Math.max(-1, Math.min(1, sample))
    
    // Convertir a Int16
    const int16 = sample < 0 ? sample * 0x8000 : sample * 0x7FFF
    
    // Escribir en little-endian
    view.setInt16(i * 2, int16, true)
  }
  
  return buffer
}

/**
 * Concatena múltiples ArrayBuffers en uno solo
 * @param {ArrayBuffer[]} buffers - Array de buffers a concatenar
 * @returns {ArrayBuffer} Buffer concatenado
 */
export function concatenateBuffers(buffers) {
  const totalLength = buffers.reduce((acc, buf) => acc + buf.byteLength, 0)
  const result = new Uint8Array(totalLength)
  
  let offset = 0
  for (const buffer of buffers) {
    result.set(new Uint8Array(buffer), offset)
    offset += buffer.byteLength
  }
  
  return result.buffer
}

/**
 * Convierte ArrayBuffer a Float32Array
 * @param {ArrayBuffer} buffer - Buffer PCM Int16
 * @returns {Float32Array} Audio en Float32
 */
export function pcm16ToFloat32(buffer) {
  const view = new DataView(buffer)
  const samples = buffer.byteLength / 2
  const float32 = new Float32Array(samples)
  
  for (let i = 0; i < samples; i++) {
    const int16 = view.getInt16(i * 2, true)
    float32[i] = int16 / (int16 < 0 ? 0x8000 : 0x7FFF)
  }
  
  return float32
}
