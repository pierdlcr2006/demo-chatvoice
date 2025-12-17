import { useRef, useCallback, useState, useEffect } from 'react'

/**
 * Hook para reproducir audio en streaming usando AudioWorklet
 * 
 * Reproduce chunks de audio MP3 que llegan del backend de forma continua.
 * Usa AudioWorklet para streaming de baja latencia.
 * Soporta interrupción inmediata (barge-in).
 * 
 * @returns {Object} { isPlaying, playChunk, stop, clearQueue }
 */
export function useAudioPlayer() {
  const audioContextRef = useRef(null)
  const workletNodeRef = useRef(null)
  const isInitializedRef = useRef(false)
  
  const [isPlaying, setIsPlaying] = useState(false)

  /**
   * Inicializa el AudioContext y AudioWorklet
   */
  const initialize = useCallback(async () => {
    if (isInitializedRef.current) {
      return
    }

    try {
      // Crear AudioContext con sample rate del backend (24kHz para TTS de OpenAI)
      const audioContext = new AudioContext({ sampleRate: 24000 })
      audioContextRef.current = audioContext

      // Cargar AudioWorklet
      await audioContext.audioWorklet.addModule('/audio-playback-processor.js')

      // Crear nodo AudioWorklet
      const workletNode = new AudioWorkletNode(audioContext, 'audio-playback-processor')
      
      // Conectar a los speakers
      workletNode.connect(audioContext.destination)
      
      // Escuchar eventos del worklet
      workletNode.port.onmessage = (event) => {
        if (event.data.type === 'ended') {
          console.log('🔚 AudioWorklet: Reproducción terminada')
          setIsPlaying(false)
        } else if (event.data.type === 'stopped') {
          console.log('⏹️ AudioWorklet: Detenido')
          setIsPlaying(false)
        } else if (event.data.type === 'debug') {
          console.log('🔧 AudioWorklet:', event.data.message)
        }
      }
      
      workletNodeRef.current = workletNode
      isInitializedRef.current = true
      
      console.log('🎵 AudioWorklet inicializado @ 24kHz')
      
    } catch (error) {
      console.error('❌ Error inicializando AudioWorklet:', error)
      throw error
    }
  }, [])

  /**
   * Decodifica MP3 a Float32Array y lo envía al AudioWorklet
   * @param {ArrayBuffer} audioData - Chunk de audio en formato MP3
   */
  const playChunk = useCallback(async (audioData) => {
    try {
      console.log(`🎵 Recibido chunk de audio: ${audioData.byteLength} bytes`)
      
      // Inicializar si no está listo
      if (!isInitializedRef.current) {
        await initialize()
      }

      const audioContext = audioContextRef.current
      const workletNode = workletNodeRef.current

      if (!audioContext || !workletNode) {
        console.error('AudioContext o WorkletNode no disponible')
        return
      }

      // Reanudar AudioContext si está suspendido
      if (audioContext.state === 'suspended') {
        console.log('⚡ Reanudando AudioContext...')
        await audioContext.resume()
      }

      // Decodificar MP3 a AudioBuffer
      const audioBuffer = await audioContext.decodeAudioData(audioData.slice(0))
      
      // Obtener datos Float32 del canal 0 (mono)
      const channelData = audioBuffer.getChannelData(0)
      
      console.log(`✅ Chunk decodificado: ${channelData.length} samples (${audioBuffer.duration.toFixed(2)}s)`)
      
      // Enviar samples al AudioWorklet
      workletNode.port.postMessage({
        type: 'audio',
        samples: channelData
      })
      
      setIsPlaying(true)
      
    } catch (error) {
      console.error('❌ Error decodificando/reproduciendo chunk:', error)
    }
  }, [initialize])

  /**
   * Detiene inmediatamente la reproducción (barge-in)
   */
  const stop = useCallback(() => {
    if (!workletNodeRef.current) {
      return
    }
    
    console.log('🛑 Deteniendo reproducción de audio')
    
    // Enviar comando STOP al AudioWorklet
    workletNodeRef.current.port.postMessage({ type: 'stop' })
    
    setIsPlaying(false)
  }, [])

  /**
   * Limpia la cola sin detener el audio actual
   */
  const clearQueue = useCallback(() => {
    if (!workletNodeRef.current) {
      return
    }
    
    workletNodeRef.current.port.postMessage({ type: 'clear' })
  }, [])

  /**
   * Cleanup al desmontar
   */
  useEffect(() => {
    return () => {
      // Detener reproducción
      if (workletNodeRef.current) {
        workletNodeRef.current.port.postMessage({ type: 'stop' })
        workletNodeRef.current.disconnect()
        workletNodeRef.current = null
      }
      
      // Cerrar AudioContext
      if (audioContextRef.current) {
        audioContextRef.current.close()
        audioContextRef.current = null
      }
      
      isInitializedRef.current = false
    }
  }, [])

  return {
    isPlaying,
    playChunk,
    stop,
    clearQueue
  }
}
