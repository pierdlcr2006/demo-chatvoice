import { useEffect, useRef, useCallback, useState } from 'react'

/**
 * Hook para manejar conexión WebSocket con el backend
 * 
 * @param {string} url - URL del WebSocket (ej: ws://localhost:8000/ws/chat/voice)
 * @param {Object} callbacks - Callbacks para eventos
 * @param {Function} callbacks.onAudioChunk - Callback cuando llega chunk de audio
 * @param {Function} callbacks.onEvent - Callback cuando llega evento JSON
 * @param {Function} callbacks.onConnect - Callback cuando se conecta
 * @param {Function} callbacks.onDisconnect - Callback cuando se desconecta
 * @param {Function} callbacks.onError - Callback cuando hay error
 * @returns {Object} { isConnected, sendAudio, connect, disconnect }
 */
export function useWebSocket(url, callbacks = {}) {
  const wsRef = useRef(null)
  const [isConnected, setIsConnected] = useState(false)
  const reconnectTimeoutRef = useRef(null)
  const reconnectAttemptsRef = useRef(0)
  const MAX_RECONNECT_ATTEMPTS = 5
  
  const {
    onAudioChunk,
    onEvent,
    onConnect,
    onDisconnect,
    onError
  } = callbacks

  /**
   * Envía audio PCM al backend
   * @param {ArrayBuffer} audioData - Audio en formato PCM Int16
   */
  const sendAudio = useCallback((audioData) => {
    if (wsRef.current && wsRef.current.readyState === WebSocket.OPEN) {
      wsRef.current.send(audioData)
    }
  }, [])

  /**
   * Conecta al WebSocket
   */
  const connect = useCallback(() => {
    if (wsRef.current?.readyState === WebSocket.OPEN) {
      return // Ya conectado
    }

    try {
      const ws = new WebSocket(url)
      ws.binaryType = 'arraybuffer'

      ws.onopen = () => {
        console.log('✅ WebSocket conectado')
        setIsConnected(true)
        reconnectAttemptsRef.current = 0
        onConnect?.()
      }

      ws.onmessage = (event) => {
        if (event.data instanceof ArrayBuffer) {
          // Audio binario del backend
          onAudioChunk?.(event.data)
        } else {
          // Evento JSON
          try {
            const eventData = JSON.parse(event.data)
            onEvent?.(eventData)
          } catch (error) {
            console.error('Error parseando evento JSON:', error)
          }
        }
      }

      ws.onerror = (error) => {
        console.error('❌ Error en WebSocket:', error)
        onError?.(error)
      }

      ws.onclose = () => {
        console.log('🔌 WebSocket desconectado')
        setIsConnected(false)
        wsRef.current = null
        onDisconnect?.()

        // Intentar reconexión automática
        if (reconnectAttemptsRef.current < MAX_RECONNECT_ATTEMPTS) {
          reconnectAttemptsRef.current++
          const delay = Math.min(1000 * reconnectAttemptsRef.current, 5000)
          console.log(`🔄 Reconectando en ${delay}ms (intento ${reconnectAttemptsRef.current}/${MAX_RECONNECT_ATTEMPTS})`)
          
          reconnectTimeoutRef.current = setTimeout(() => {
            connect()
          }, delay)
        }
      }

      wsRef.current = ws
    } catch (error) {
      console.error('Error creando WebSocket:', error)
      onError?.(error)
    }
  }, [url, onAudioChunk, onEvent, onConnect, onDisconnect, onError])

  /**
   * Desconecta el WebSocket
   */
  const disconnect = useCallback(() => {
    if (!wsRef.current && !reconnectTimeoutRef.current) {
      return // Ya está desconectado
    }
    
    if (reconnectTimeoutRef.current) {
      clearTimeout(reconnectTimeoutRef.current)
      reconnectTimeoutRef.current = null
    }
    
    if (wsRef.current) {
      wsRef.current.close()
      wsRef.current = null
    }
    
    setIsConnected(false)
    reconnectAttemptsRef.current = MAX_RECONNECT_ATTEMPTS // Prevenir reconexión
  }, [])

  // Cleanup al desmontar
  useEffect(() => {
    return () => {
      disconnect()
    }
  }, [disconnect])

  return {
    isConnected,
    sendAudio,
    connect,
    disconnect
  }
}
