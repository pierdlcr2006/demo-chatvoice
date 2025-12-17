import { useState, useCallback, useEffect, useRef } from 'react'
import { useWebSocket } from './hooks/useWebSocket'
import { useMicrophone } from './hooks/useMicrophone'
import { useAudioPlayer } from './hooks/useAudioPlayer'
import './App.css'

/**
 * Componente principal de la aplicación de chat de voz
 * 
 * Arquitectura:
 * 1. Captura audio del micrófono → Envía al backend vía WebSocket
 * 2. Recibe audio TTS del backend → Reproduce en streaming
 * 3. Soporta interrupción (barge-in) cuando el usuario habla
 */
function App() {
  // Estado de la UI
  const [connectionStatus, setConnectionStatus] = useState('disconnected')
  const [backendState, setBackendState] = useState('idle')
  const [transcription, setTranscription] = useState('')
  const [assistantMessage, setAssistantMessage] = useState('')
  const [stats, setStats] = useState(null)
  
  // Flag para saber si el backend está hablando
  const isSpeakingRef = useRef(false)

  // ============================================
  // Hook: Reproducción de audio (TTS del backend)
  // ============================================
  const audioPlayer = useAudioPlayer()

  // ============================================
  // Hook: WebSocket
  // ============================================
  const ws = useWebSocket('ws://localhost:8000/ws/chat/voice', {
    onConnect: () => {
      console.log('✅ Conectado al backend')
      setConnectionStatus('connected')
    },
    
    onDisconnect: () => {
      console.log('🔌 Desconectado del backend')
      setConnectionStatus('disconnected')
      setBackendState('idle')
    },
    
    onError: (error) => {
      console.error('❌ Error en WebSocket:', error)
      setConnectionStatus('error')
    },
    
    onAudioChunk: (audioData) => {
      // Audio MP3 del backend (TTS)
      audioPlayer.playChunk(audioData)
    },
    
    onEvent: (event) => {
      console.log('📨 Evento del backend:', event)
      
      switch (event.type) {
        case 'connected':
          setBackendState('listening')
          break
          
        case 'listening':
          setBackendState('listening')
          break
          
        case 'recording_started':
          setBackendState('recording')
          // CRÍTICO: Si estamos reproduciendo audio y el usuario empezó a hablar,
          // detener inmediatamente (barge-in agresivo)
          if (isSpeakingRef.current || audioPlayer.isPlaying) {
            console.log('🔇 Barge-in detectado (recording_started) - deteniendo audio')
            audioPlayer.stop()
            isSpeakingRef.current = false
          }
          break
          
        case 'recording_ended':
          // La grabación terminó (VAD detectó silencio)
          setBackendState('processing')
          break
          
        case 'processing_started':
          setBackendState('processing')
          break
          
        case 'transcription':
          setTranscription(event.text || '')
          break
          
        case 'chat_response':
          console.log('💬 Respuesta del chat:', event.text)
          setAssistantMessage(event.text || '')
          break
          
        case 'speaking_started':
          setBackendState('speaking')
          isSpeakingRef.current = true
          break
          
        case 'speaking_ended':
          // El backend terminó de hablar
          isSpeakingRef.current = false
          setBackendState('listening')
          break
          
        case 'interrupted':
        case 'streaming_stopped':
          // El backend detectó interrupción o terminó de hablar
          audioPlayer.stop()
          isSpeakingRef.current = false
          setBackendState('listening')
          break
          
        case 'stats':
          setStats(event.data)
          break
          
        case 'error':
          console.error('Error del backend:', event.message)
          setBackendState('error')
          break
          
        default:
          console.log('Evento desconocido:', event)
      }
    }
  })

  // ============================================
  // Hook: Captura de audio (Micrófono)
  // ============================================
  const microphone = useMicrophone({
    sampleRate: 16000,
    onAudioData: (pcmData) => {
      // BARGE-IN PREVENTIVO: Detener audio ANTES de enviar al backend
      // para latencia mínima en la interrupción
      if (isSpeakingRef.current || audioPlayer.isPlaying) {
        audioPlayer.stop()
        isSpeakingRef.current = false
      }
      
      // Enviar audio al backend
      ws.sendAudio(pcmData)
    }
  })

  // ============================================
  // Handlers de la UI
  // ============================================
  
  const handleConnect = useCallback(() => {
    ws.connect()
  }, [ws])

  const handleDisconnect = useCallback(() => {
    if (ws.isConnected || microphone.isRecording || audioPlayer.isPlaying) {
      microphone.stopRecording()
      audioPlayer.stop()
      ws.disconnect()
    }
  }, [microphone, audioPlayer, ws])

  const handleStartRecording = useCallback(async () => {
    if (!ws.isConnected) {
      alert('Primero conecta al servidor')
      return
    }
    
    await microphone.startRecording()
  }, [microphone, ws])

  const handleStopRecording = useCallback(() => {
    microphone.stopRecording()
  }, [microphone])

  // ============================================
  // Cleanup al desmontar
  // ============================================
  useEffect(() => {
    return () => {
      // Solo cleanup si está activo
      if (microphone.isRecording) microphone.stopRecording()
      if (audioPlayer.isPlaying) audioPlayer.stop()
      if (ws.isConnected) ws.disconnect()
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [])

  // ============================================
  // Render
  // ============================================
  
  return (
    <div className="app">
      <header className="app-header">
        <h1>🎤 Chat de Voz en Tiempo Real</h1>
        <p className="subtitle">Prueba técnica - MVP similar a ChatGPT Voice</p>
      </header>

      <main className="app-main">
        {/* Panel de Control */}
        <section className="control-panel">
          <h2>Control</h2>
          
          <div className="button-group">
            {!ws.isConnected ? (
              <button 
                onClick={handleConnect}
                className="btn btn-primary"
              >
                🔌 Conectar al Servidor
              </button>
            ) : (
              <button 
                onClick={handleDisconnect}
                className="btn btn-danger"
              >
                🔌 Desconectar
              </button>
            )}
          </div>

          <div className="button-group">
            {!microphone.isRecording ? (
              <button 
                onClick={handleStartRecording}
                className="btn btn-success"
                disabled={!ws.isConnected}
              >
                🎤 Iniciar Grabación
              </button>
            ) : (
              <button 
                onClick={handleStopRecording}
                className="btn btn-warning"
              >
                🛑 Detener Grabación
              </button>
            )}
          </div>
        </section>

        {/* Estado */}
        <section className="status-panel">
          <h2>Estado</h2>
          
          <div className="status-grid">
            <div className="status-item">
              <span className="label">Conexión:</span>
              <span className={`value status-${connectionStatus}`}>
                {connectionStatus === 'connected' ? '✅ Conectado' : 
                 connectionStatus === 'error' ? '❌ Error' : 
                 '⭕ Desconectado'}
              </span>
            </div>
            
            <div className="status-item">
              <span className="label">Micrófono:</span>
              <span className={`value ${microphone.isRecording ? 'status-recording' : ''}`}>
                {microphone.isRecording ? '🔴 Grabando' : '⭕ Detenido'}
              </span>
            </div>
            
            <div className="status-item">
              <span className="label">Backend:</span>
              <span className={`value status-${backendState}`}>
                {backendState === 'listening' ? '👂 Escuchando' :
                 backendState === 'recording' ? '🎙️ Grabando' :
                 backendState === 'processing' ? '⚙️ Procesando' :
                 backendState === 'speaking' ? '🗣️ Hablando' :
                 backendState === 'error' ? '❌ Error' :
                 '⭕ Idle'}
              </span>
            </div>
            
            <div className="status-item">
              <span className="label">Audio:</span>
              <span className={`value ${audioPlayer.isPlaying ? 'status-playing' : ''}`}>
                {audioPlayer.isPlaying ? '🔊 Reproduciendo' : '🔇 Silencio'}
              </span>
            </div>
          </div>
        </section>

        {/* Conversación */}
        <section className="conversation-panel">
          <h2>Conversación</h2>
          
          {transcription && (
            <div className="message user-message">
              <div className="message-header">👤 Tú:</div>
              <div className="message-content">{transcription}</div>
            </div>
          )}
          
          {assistantMessage && (
            <div className="message assistant-message">
              <div className="message-header">🤖 Asistente:</div>
              <div className="message-content">{assistantMessage}</div>
            </div>
          )}
          
          {!transcription && !assistantMessage && (
            <div className="empty-state">
              Conecta y comienza a hablar...
            </div>
          )}
        </section>

        {/* Estadísticas (opcional) */}
        {stats && (
          <section className="stats-panel">
            <h2>Estadísticas</h2>
            <pre>{JSON.stringify(stats, null, 2)}</pre>
          </section>
        )}

        {/* Errores */}
        {microphone.error && (
          <section className="error-panel">
            <h2>⚠️ Error</h2>
            <p>{microphone.error}</p>
          </section>
        )}
      </main>

      <footer className="app-footer">
        <p>
          Arquitectura: React + WebSocket + Web Audio API + AudioWorklet
        </p>
      </footer>
    </div>
  )
}

export default App
