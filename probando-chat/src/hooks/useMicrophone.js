import { useRef, useCallback, useState, useEffect } from 'react'
import { float32ToPCM16 } from '../utils/audioProcessing'

/**
 * Hook para capturar audio del micrófono usando AudioWorklet
 * 
 * @param {Object} options - Opciones de configuración
 * @param {number} options.sampleRate - Sample rate (16000 Hz por defecto)
 * @param {Function} options.onAudioData - Callback cuando hay audio disponible
 * @returns {Object} { isRecording, startRecording, stopRecording, error }
 */
export function useMicrophone(options = {}) {
  const {
    sampleRate = 16000,
    onAudioData
  } = options
  
  const audioContextRef = useRef(null)
  const streamRef = useRef(null)
  const workletNodeRef = useRef(null)
  const sourceNodeRef = useRef(null)
  
  const [isRecording, setIsRecording] = useState(false)
  const [error, setError] = useState(null)

  /**
   * Inicia la captura de audio
   */
  const startRecording = useCallback(async () => {
    try {
      setError(null)
      
      // 1. Solicitar permisos de micrófono
      const stream = await navigator.mediaDevices.getUserMedia({
        audio: {
          sampleRate,
          channelCount: 1,
          echoCancellation: true,
          noiseSuppression: true,
          autoGainControl: true
        }
      })
      
      streamRef.current = stream
      
      // 2. Crear AudioContext
      const audioContext = new AudioContext({ sampleRate })
      audioContextRef.current = audioContext
      
      // 3. Cargar AudioWorklet
      await audioContext.audioWorklet.addModule('/audio-capture-processor.js')
      
      // 4. Crear nodos
      const source = audioContext.createMediaStreamSource(stream)
      const workletNode = new AudioWorkletNode(audioContext, 'audio-capture-processor')
      
      // 5. Escuchar audio del worklet
      workletNode.port.onmessage = (event) => {
        if (event.data.type === 'audiodata') {
          // Convertir Float32 array a Float32Array
          const float32Array = new Float32Array(event.data.data)
          
          // Convertir a PCM Int16
          const pcm16Data = float32ToPCM16(float32Array)
          
          // Enviar al callback
          onAudioData?.(pcm16Data)
        }
      }
      
      // 6. Conectar: Micrófono → Worklet → (No output, solo procesamiento)
      source.connect(workletNode)
      // No conectamos a destination para no escuchar el micrófono
      
      workletNodeRef.current = workletNode
      sourceNodeRef.current = source
      
      setIsRecording(true)
      console.log('🎤 Captura de audio iniciada')
      
    } catch (err) {
      console.error('Error al iniciar captura de audio:', err)
      setError(err.message)
      stopRecording()
    }
  }, [sampleRate, onAudioData])

  /**
   * Detiene la captura de audio
   */
  const stopRecording = useCallback(() => {
    if (!isRecording) {
      return // Ya está detenido
    }
    
    // Desconectar nodos
    if (workletNodeRef.current) {
      workletNodeRef.current.port.postMessage({ type: 'clear' })
      workletNodeRef.current.disconnect()
      workletNodeRef.current = null
    }
    
    if (sourceNodeRef.current) {
      sourceNodeRef.current.disconnect()
      sourceNodeRef.current = null
    }
    
    // Cerrar stream
    if (streamRef.current) {
      streamRef.current.getTracks().forEach(track => track.stop())
      streamRef.current = null
    }
    
    // Cerrar AudioContext
    if (audioContextRef.current) {
      audioContextRef.current.close()
      audioContextRef.current = null
    }
    
    setIsRecording(false)
    console.log('🛑 Captura de audio detenida')
  }, [])

  // Cleanup al desmontar
  useEffect(() => {
    return () => {
      stopRecording()
    }
  }, [stopRecording])

  return {
    isRecording,
    startRecording,
    stopRecording,
    error
  }
}
