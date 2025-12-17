/**
 * AudioWorklet Processor para captura de audio
 * Este archivo se ejecuta en el hilo de audio (separado del hilo principal)
 * 
 * Captura audio del micrófono y lo envía al hilo principal en chunks
 */

class AudioCaptureProcessor extends AudioWorkletProcessor {
  constructor() {
    super()
    
    // Buffer para acumular samples
    this.buffer = []
    
    // Tamaño del chunk a enviar (512 samples ≈ 32ms @ 16kHz)
    this.chunkSize = 512
    
    // Escuchar mensajes del hilo principal
    this.port.onmessage = (event) => {
      if (event.data.type === 'clear') {
        this.buffer = []
      }
    }
  }
  
  /**
   * Procesa audio en tiempo real
   * Se llama 128 samples a la vez @ sampleRate (16kHz = cada 8ms)
   */
  process(inputs, outputs, parameters) {
    const input = inputs[0]
    
    if (input.length > 0) {
      // Canal 0 (mono)
      const channelData = input[0]
      
      // Agregar samples al buffer
      for (let i = 0; i < channelData.length; i++) {
        this.buffer.push(channelData[i])
      }
      
      // Si tenemos suficientes samples, enviar chunk
      while (this.buffer.length >= this.chunkSize) {
        const chunk = this.buffer.splice(0, this.chunkSize)
        
        // Enviar al hilo principal
        this.port.postMessage({
          type: 'audiodata',
          data: chunk
        })
      }
    }
    
    // Retornar true para seguir procesando
    return true
  }
}

// Registrar el procesador
registerProcessor('audio-capture-processor', AudioCaptureProcessor)
