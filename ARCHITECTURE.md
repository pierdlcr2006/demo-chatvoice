```
┌─────────────────────────────────────────────────────────────────────────────────────┐
│                           VOICE CHAT MVP - ARQUITECTURA                             │
└─────────────────────────────────────────────────────────────────────────────────────┘

┌──────────────────┐
│     CLIENTE      │
│   (Navegador/    │
│    App Móvil)    │
└────────┬─────────┘
         │
         │ WebSocket Full-Duplex
         │ ws://localhost:8000/ws/chat/voice
         │
         │ ↓ Audio chunks (PCM 16kHz mono)
         │ ↑ Audio chunks (TTS) + Eventos JSON
         │
┌────────▼─────────────────────────────────────────────────────────────────────────┐
│                          FASTAPI SERVER (main.py)                                │
│                                                                                  │
│  ┌────────────────────────────────────────────────────────────────────────────┐ │
│  │              VoiceConnectionHandler (voice_handler.py)                     │ │
│  │                                                                            │ │
│  │  ┌──────────────────────────────────────────────────────────────────┐     │ │
│  │  │         ConnectionStateManager (state_manager.py)                │     │ │
│  │  │                                                                  │     │ │
│  │  │  Estados:                      Barge-in:                        │     │ │
│  │  │  • IDLE                        • Cancelar TTS Task              │     │ │
│  │  │  • LISTENING                   • Señalar cancellation_token     │     │ │
│  │  │  • RECORDING       ◄───────────• Transición INTERRUPTED         │     │ │
│  │  │  • PROCESSING                  • Notificar cliente              │     │ │
│  │  │  • SPEAKING                                                     │     │ │
│  │  │  • INTERRUPTED                                                  │     │ │
│  │  └──────────────────────────────────────────────────────────────────┘     │ │
│  │                                                                            │ │
│  │  FLUJO PRINCIPAL:                                                          │ │
│  │                                                                            │ │
│  │  Audio Chunk                                                               │ │
│  │      ↓                                                                     │ │
│  │  ┌─────────────────────┐                                                  │ │
│  │  │   SileroVAD         │  ◄── Modelo PyTorch                              │ │
│  │  │  (silero_vad.py)    │      • Detecta inicio voz                        │ │
│  │  │                     │      • Detecta fin voz                           │ │
│  │  │  threshold: 0.5     │      • Filtra ruido                              │ │
│  │  │  silence: 500ms     │                                                  │ │
│  │  └──────────┬──────────┘                                                  │ │
│  │             │                                                              │ │
│  │             │ VAD Result                                                   │ │
│  │             ↓                                                              │ │
│  │  ┌─────────────────────┐                                                  │ │
│  │  │ ¿Inicio de voz?     │                                                  │ │
│  │  └──────────┬──────────┘                                                  │ │
│  │             │ Sí                                                           │ │
│  │             ↓                                                              │ │
│  │  ┌─────────────────────┐                                                  │ │
│  │  │ ¿Estamos hablando?  │─── Sí ──► BARGE-IN                               │ │
│  │  │  (SPEAKING state)   │          • Cancel TTS                            │ │
│  │  └──────────┬──────────┘          • Set cancellation_token                │ │
│  │             │ No                  • Send interrupt event                  │ │
│  │             ↓                                                              │ │
│  │  ┌─────────────────────┐                                                  │ │
│  │  │  Buffer de Audio    │  ◄── Acumular chunks mientras hay voz            │ │
│  │  └──────────┬──────────┘                                                  │ │
│  │             │                                                              │ │
│  │             │ Fin de voz detectado                                         │ │
│  │             ↓                                                              │ │
│  │  ┌─────────────────────┐                                                  │ │
│  │  │   WhisperSTT        │  ◄─┐                                             │ │
│  │  │    (stt.py)         │    │                                             │ │
│  │  │                     │    │ OpenAI API                                  │ │
│  │  │ • PCM → WAV         │    │ Whisper Model                               │ │
│  │  │ • Transcripción     │  ──┘                                             │ │
│  │  └──────────┬──────────┘                                                  │ │
│  │             │                                                              │ │
│  │             │ Texto transcrito                                             │ │
│  │             ↓                                                              │ │
│  │  ┌─────────────────────┐                                                  │ │
│  │  │   ChatService       │  ◄─┐                                             │ │
│  │  │    (chat.py)        │    │                                             │ │
│  │  │                     │    │ OpenAI API                                  │ │
│  │  │ • Streaming tokens  │    │ GPT-4o-mini                                 │ │
│  │  │ • Historial (10)    │  ──┘                                             │ │
│  │  └──────────┬──────────┘                                                  │ │
│  │             │                                                              │ │
│  │             │ Stream de tokens                                             │ │
│  │             ↓                                                              │ │
│  │  ┌─────────────────────┐                                                  │ │
│  │  │   TTSService        │  ◄─┐                                             │ │
│  │  │    (tts.py)         │    │                                             │ │
│  │  │                     │    │ OpenAI API                                  │ │
│  │  │ • Frases → Audio    │    │ TTS Model (alloy)                           │ │
│  │  │ • Streaming chunks  │  ──┘                                             │ │
│  │  │ • Cancelable ✓      │                                                  │ │
│  │  └──────────┬──────────┘                                                  │ │
│  │             │                                                              │ │
│  │             │ Audio chunks                                                 │ │
│  │             ↓                                                              │ │
│  │  Enviar a Cliente (WebSocket.send_bytes)                                  │ │
│  └────────────────────────────────────────────────────────────────────────────┘ │
└──────────────────────────────────────────────────────────────────────────────────┘


┌─────────────────────────────────────────────────────────────────────────────────────┐
│                          DIAGRAMA DE SECUENCIA - BARGE-IN                           │
└─────────────────────────────────────────────────────────────────────────────────────┘

Cliente          WebSocket        VAD         StateManager      TTS Task
   │                 │             │               │               │
   │                 │             │               │               │ (reproduciendo)
   │  Audio chunk    │             │               │               │
   │ ───────────────►│             │               │               │
   │                 │  Analizar   │               │               │
   │                 │ ───────────►│               │               │
   │                 │             │               │               │
   │                 │  ¡Voz!      │               │               │
   │                 │ ◄───────────│               │               │
   │                 │             │               │               │
   │                 │             │  ¿SPEAKING?   │               │
   │                 │             │ ─────────────►│               │
   │                 │             │      Sí       │               │
   │                 │             │ ◄─────────────│               │
   │                 │             │               │               │
   │                 │             │  handle_barge_in()            │
   │                 │             │ ─────────────►│               │
   │                 │             │               │  Cancel!      │
   │                 │             │               │ ─────────────►│
   │                 │             │               │               │ ✗ Cancelled
   │                 │             │               │  Set token    │
   │                 │             │               │ ─────────────►│
   │                 │             │               │               │
   │ ◄──{"type": "interrupted"}────────────────────│               │
   │                 │             │               │               │
   │                 │             │  → INTERRUPTED│               │
   │                 │             │               │               │
   │                 │  Continuar grabación        │               │
   │                 │             │  → RECORDING  │               │
   │                 │             │               │               │


┌─────────────────────────────────────────────────────────────────────────────────────┐
│                         FORMATO DE DATOS - WEBSOCKET                                │
└─────────────────────────────────────────────────────────────────────────────────────┘

ENTRADA (Cliente → Servidor):
════════════════════════════

1. Audio Chunks (Binario):
   ┌────────────────────────────────────┐
   │ PCM Raw Audio                      │
   │ • Formato: int16 (signed)          │
   │ • Sample Rate: 16000 Hz            │
   │ • Canales: 1 (mono)                │
   │ • Chunk Size: 480 bytes (30ms)     │
   │ • Endianness: Little-endian        │
   └────────────────────────────────────┘

2. Mensajes de Control (JSON):
   {"type": "ping"}
   {"type": "reset"}
   {"type": "get_stats"}


SALIDA (Servidor → Cliente):
════════════════════════════

1. Audio Chunks (Binario):
   ┌────────────────────────────────────┐
   │ TTS Audio Output                   │
   │ • Formato: PCM/MP3                 │
   │ • Variable chunk size              │
   │ • Streaming continuo               │
   └────────────────────────────────────┘

2. Eventos (JSON):
   {"type": "connected", "message": "..."}
   {"type": "recording_started"}
   {"type": "recording_ended"}
   {"type": "processing_started"}
   {"type": "transcription", "text": "Hola mundo"}
   {"type": "speaking_started"}
   {"type": "speaking_ended"}
   {"type": "interrupted", "message": "TTS interrumpido"}
   {"type": "error", "message": "..."}
   {"type": "stats", "data": {...}}


┌─────────────────────────────────────────────────────────────────────────────────────┐
│                            MATRIZ DE RESPONSABILIDADES                              │
└─────────────────────────────────────────────────────────────────────────────────────┘

┌─────────────────────────┬────────────────────────────────────────────────────────┐
│ Componente              │ Responsabilidad                                        │
├─────────────────────────┼────────────────────────────────────────────────────────┤
│ main.py                 │ • Inicializar FastAPI                                  │
│                         │ • Endpoint WebSocket                                   │
│                         │ • CORS middleware                                      │
├─────────────────────────┼────────────────────────────────────────────────────────┤
│ VoiceConnectionHandler  │ • Ciclo de vida WebSocket                              │
│                         │ • Orquestar servicios                                  │
│                         │ • Procesar chunks de audio                             │
│                         │ • Enviar eventos al cliente                            │
├─────────────────────────┼────────────────────────────────────────────────────────┤
│ ConnectionStateManager  │ • Gestión de estados                                   │
│                         │ • Validar transiciones                                 │
│                         │ • Manejar barge-in                                     │
│                         │ • Buffer de audio                                      │
│                         │ • Estadísticas de sesión                               │
├─────────────────────────┼────────────────────────────────────────────────────────┤
│ SileroVAD               │ • Cargar modelo PyTorch                                │
│                         │ • Detectar inicio de voz                               │
│                         │ • Detectar fin de voz                                  │
│                         │ • Normalización de audio                               │
├─────────────────────────┼────────────────────────────────────────────────────────┤
│ WhisperSTT              │ • Cliente OpenAI Whisper                               │
│                         │ • Conversión PCM → WAV                                 │
│                         │ • Transcripción de audio                               │
├─────────────────────────┼────────────────────────────────────────────────────────┤
│ ChatService             │ • Cliente OpenAI Chat                                  │
│                         │ • Streaming de tokens                                  │
│                         │ • Gestión de historial                                 │
│                         │ • System prompt                                        │
├─────────────────────────┼────────────────────────────────────────────────────────┤
│ TTSService              │ • Cliente OpenAI TTS                                   │
│                         │ • Streaming de audio                                   │
│                         │ • Detección de frases                                  │
│                         │ • Cancelación por token                                │
└─────────────────────────┴────────────────────────────────────────────────────────┘
```
