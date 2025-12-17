/**
 * AudioWorklet Processor para reproducción de audio en streaming
 * Este archivo se ejecuta en el hilo de audio (separado del hilo principal)
 * 
 * Reproduce chunks de audio MP3 decodificado que llegan del backend de forma continua
 * Permite interrupción inmediata (barge-in)
 */

class AudioPlaybackProcessor extends AudioWorkletProcessor {
  constructor() {
    super()
    
    // Cola de samples Float32 pendientes de reproducir
    this.sampleQueue = []
    
    // Flag para saber si estamos reproduciendo
    this.isPlaying = false
    
    // Contador para debugging (log cada 1000 procesos ≈ cada 5 segundos)
    this.processCount = 0
    this.lastLogTime = 0
    
    // Escuchar mensajes del hilo principal
    this.port.onmessage = (event) => {
      const { type, samples } = event.data
      
      switch (type) {
        case 'audio':
          // Nuevo chunk de audio decodificado (Float32Array)
          if (samples && samples.length > 0) {
            // Agregar samples a la cola
            for (let i = 0; i < samples.length; i++) {
              this.sampleQueue.push(samples[i])
            }
            this.isPlaying = true
            
            // Log para debugging
            this.port.postMessage({ 
              type: 'debug', 
              message: `📥 Agregados ${samples.length} samples a la cola. Total en cola: ${this.sampleQueue.length}` 
            })
          }
          break
          
        case 'stop':
          // Detener reproducción inmediatamente
          const clearedSamples = this.sampleQueue.length
          this.sampleQueue = []
          this.isPlaying = false
          
          // Notificar al hilo principal
          this.port.postMessage({ type: 'stopped' })
          this.port.postMessage({ 
            type: 'debug', 
            message: `🛑 Detenido. ${clearedSamples} samples descartados` 
          })
          break
          
        case 'clear':
          // Limpiar cola sin detener
          this.sampleQueue = []
          break
      }
    }
  }
  
  /**
   * Procesa audio en tiempo real
   * Se llama 128 samples a la vez @ sampleRate
   */
  process(inputs, outputs, parameters) {
    const output = outputs[0]
    
    if (output.length === 0) {
      return true
    }
    
    const channelData = output[0] // Canal 0 (mono)
    const framesToFill = channelData.length // 128 samples
    
    // Debug cada 1000 procesos
    this.processCount++
    if (this.processCount % 1000 === 0) {
      this.port.postMessage({ 
        type: 'debug', 
        message: `🔄 process() ejecutado ${this.processCount} veces. Cola: ${this.sampleQueue.length} samples, isPlaying: ${this.isPlaying}` 
      })
    }
    
    for (let i = 0; i < framesToFill; i++) {
      if (this.sampleQueue.length > 0) {
        // Reproducir sample de la cola
        channelData[i] = this.sampleQueue.shift()
      } else {
        // No hay más audio, reproducir silencio
        channelData[i] = 0
        if (this.isPlaying) {
          this.isPlaying = false
          // Notificar que terminó la reproducción
          this.port.postMessage({ type: 'ended' })
          this.port.postMessage({ 
            type: 'debug', 
            message: '🔚 Cola vacía - reproducción terminada' 
          })
        }
      }
    }
    
    return true
  }
}

// Registrar el procesador
registerProcessor('audio-playback-processor', AudioPlaybackProcessor)
