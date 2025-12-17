# 🎙️ Arquitectura de Chat de Voz en Tiempo Real

## 📊 Diagrama de Flujo de Audio

```
┌─────────────┐
│  Micrófono  │
└──────┬──────┘
       │ PCM Float32 @ 16kHz
       ↓
┌──────────────────────┐
│  AudioWorklet        │
│  (Capture)           │
│  - Chunks de 512     │
│  - Conversión F32→I16│
└──────┬───────────────┘
       │ PCM Int16
       ↓
┌──────────────────────┐
│  WebSocket           │
│  ws://localhost:8000 │
└──────┬───────────────┘
       │
       ↓
┌──────────────────────┐
│  Backend FastAPI     │
│  - VAD (Silero)      │
│  - STT (Whisper)     │
│  - Chat (GPT-4o-mini)│
│  - TTS (OpenAI)      │
└──────┬───────────────┘
       │ MP3 Chunks @ 24kHz
       ↓
┌──────────────────────┐
│  WebSocket           │
└──────┬───────────────┘
       │ ArrayBuffer (MP3)
       ↓
┌──────────────────────┐
│  decodeAudioData()   │
│  MP3 → Float32       │
└──────┬───────────────┘
       │ Float32Array @ 24kHz
       ↓
┌──────────────────────┐
│  AudioWorklet        │
│  (Playback)          │
│  - Cola de samples   │
│  - 128 samples/tick  │
└──────┬───────────────┘
       │ Audio continuo
       ↓
┌──────────────────────┐
│     Speakers         │
└──────────────────────┘
```

## 🏗️ Arquitectura de Componentes

### Hooks Custom

#### `useWebSocket.js`
- **Propósito**: Gestión de conexión WebSocket bidireccional
- **Características**:
  - Reconexión automática (max 5 intentos)
  - Manejo de mensajes binarios (audio) y JSON (eventos)
  - Callbacks para cada tipo de mensaje
  - Cleanup automático
- **API**:
  ```javascript
  const { isConnected, sendAudio, connect, disconnect } = useWebSocket(url, callbacks)
  ```

#### `useMicrophone.js`
- **Propósito**: Captura de audio del micrófono con AudioWorklet
- **Características**:
  - AudioWorklet para captura de baja latencia
  - Chunks de 512 samples (32ms @ 16kHz)
  - Conversión Float32 → PCM Int16 automática
  - Callback en tiempo real con cada chunk
- **API**:
  ```javascript
  const { isRecording, startRecording, stopRecording, error } = useMicrophone({ sampleRate, onAudioData })
  ```

#### `useAudioPlayer.js` ⚡ (REFACTORIZADO)
- **Propósito**: Reproducción de audio TTS con AudioWorklet
- **Cambios Críticos**:
  - ❌ **ELIMINADO**: Elementos `<audio>` (alta latencia)
  - ✅ **IMPLEMENTADO**: AudioWorklet para streaming real
  - ✅ **IMPLEMENTADO**: Cola de samples Float32
  - ✅ **IMPLEMENTADO**: Interrupción instantánea (< 1ms)
- **Flujo**:
  1. Recibe chunk MP3 del backend
  2. Decodifica MP3 → Float32Array
  3. Envía samples al AudioWorklet
  4. AudioWorklet reproduce 128 samples cada ~5ms
- **API**:
  ```javascript
  const { isPlaying, playChunk, stop, clearQueue } = useAudioPlayer()
  ```

### AudioWorklet Processors

#### `audio-capture-processor.js`
- **Thread**: Audio rendering thread
- **Sample Rate**: 16 kHz (micrófono)
- **Chunk Size**: 512 samples (32ms)
- **Función**: Acumula audio del micrófono y envía chunks al thread principal

#### `audio-playback-processor.js` ⚡ (REFACTORIZADO)
- **Thread**: Audio rendering thread  
- **Sample Rate**: 24 kHz (TTS de OpenAI)
- **Buffer**: Cola dinámica de samples Float32
- **Función**: Reproduce audio sample por sample sin gaps
- **Cambios Críticos**:
  - ✅ Cola de samples individuales (no chunks)
  - ✅ Comando `stop` vacía cola inmediatamente
  - ✅ Notificación de eventos (`ended`, `stopped`)

## 🔥 Barge-in (Interrupción)

### Estrategia Multi-Capa

#### 1. **Capa de Captura** (PREVENTIVO)
```javascript
onAudioData: (pcmData) => {
  // PRIMERO: Detener audio si está reproduciendo
  if (audioPlayer.isPlaying) {
    audioPlayer.stop()  // Limpia cola en AudioWorklet
  }
  // DESPUÉS: Enviar audio al backend
  ws.sendAudio(pcmData)
}
```
- **Latencia**: < 32ms (1 chunk de captura)
- **Objetivo**: Interrumpir ANTES de enviar al backend

#### 2. **Capa de Evento** (REACTIVO)
```javascript
case 'recording_started':
  if (audioPlayer.isPlaying) {
    audioPlayer.stop()
  }
```
- **Latencia**: ~50-100ms (round-trip WebSocket)
- **Objetivo**: Confirmar interrupción cuando backend detecta voz

#### 3. **Capa de Backend** (CONFIRMACIÓN)
```javascript
case 'interrupted':
case 'streaming_stopped':
  audioPlayer.stop()
```
- **Latencia**: ~100-200ms
- **Objetivo**: Sincronizar con backend que canceló TTS

### Resultado
- ✅ **Interrupción inmediata**: Audio se detiene en < 32ms
- ✅ **Sin acumulación**: Cola se limpia completamente
- ✅ **Sin clicks/pops**: AudioWorklet maneja fade implícito

## 📡 Eventos WebSocket

### Del Backend → Frontend

| Evento | Payload | Acción |
|--------|---------|--------|
| `connected` | `{ message }` | Cambiar estado a `listening` |
| `listening` | - | UI: Mostrar "escuchando" |
| `recording_started` | - | **DETENER AUDIO** + UI: "grabando" |
| `processing_started` | - | UI: Mostrar "procesando" |
| `transcription` | `{ text }` | Mostrar texto del usuario |
| `chat_response` | `{ text }` | Mostrar respuesta del asistente |
| `speaking_started` | - | Marcar flag `isSpeaking` |
| `interrupted` | - | **DETENER AUDIO** |
| `streaming_stopped` | - | **DETENER AUDIO** |
| `stats` | `{ data }` | Actualizar estadísticas |
| `error` | `{ message }` | Mostrar error |

### Del Frontend → Backend

| Tipo | Formato | Descripción |
|------|---------|-------------|
| Audio | `ArrayBuffer` (binario) | PCM Int16, mono, 16kHz |

## 🎯 Mejoras Implementadas

### 1. **AudioWorklet para Reproducción** ✅
- **Antes**: Elementos `<audio>` con latencia de 100-300ms entre chunks
- **Ahora**: AudioWorklet con latencia < 10ms
- **Beneficio**: Audio fluido sin cortes

### 2. **Barge-in Preventivo** ✅
- **Antes**: Esperaba evento del backend para interrumpir
- **Ahora**: Interrumpe en cuanto detecta captura local
- **Beneficio**: Latencia de interrupción < 32ms

### 3. **Cola de Samples (no Chunks)** ✅
- **Antes**: Cola de buffers completos
- **Ahora**: Cola de samples individuales Float32
- **Beneficio**: Interrupción granular sin desperdiciar audio

### 4. **Decodificación Asíncrona** ✅
- **Antes**: N/A (usaba `<audio>`)
- **Ahora**: `decodeAudioData()` en thread principal, reproducción en audio thread
- **Beneficio**: No bloquea el rendering

## 📊 Métricas de Rendimiento

| Métrica | Valor |
|---------|-------|
| Latencia de captura | 32ms (512 samples @ 16kHz) |
| Latencia de reproducción | ~5ms (128 samples @ 24kHz) |
| Latencia de barge-in | < 32ms |
| Tamaño de chunk enviado | 1024 bytes (512 samples × 2 bytes) |
| Tamaño promedio chunk MP3 | ~2-4 KB |
| Buffer de reproducción | Dinámico (se llena según llegada) |

## 🚀 Cómo Usar

### Iniciar Aplicación

```bash
cd probando-chat
npm install
npm run dev
```

### Flujo de Usuario

1. Click en **"Conectar al Servidor"**
   - Establece WebSocket con backend
   - Espera evento `connected`

2. Click en **"Iniciar Grabación"**
   - Solicita permisos de micrófono
   - Inicia captura con AudioWorklet
   - Envía audio al backend en tiempo real

3. **Hablar**
   - Backend detecta voz con VAD
   - Transcribe con Whisper
   - Genera respuesta con GPT-4o-mini
   - Sintetiza con TTS de OpenAI
   - Envía MP3 chunks al frontend

4. **Escuchar Respuesta**
   - Frontend decodifica MP3
   - AudioWorklet reproduce en streaming
   - Audio fluido sin cortes

5. **Interrumpir** (Barge-in)
   - Hablar mientras el asistente responde
   - Audio se detiene en < 32ms
   - Backend cancela generación de TTS
   - Nuevo ciclo de conversación

## 🔧 Debugging

### Consola del Navegador

```javascript
// Ver estado del AudioContext
audioContextRef.current.state  // 'running' | 'suspended' | 'closed'

// Ver cola de reproducción (desde AudioWorklet)
// El worklet notifica cuando termina con event.type = 'ended'

// Ver si está grabando
microphone.isRecording  // true | false

// Ver si está reproduciendo
audioPlayer.isPlaying  // true | false
```

### Logs Importantes

- `🎵 AudioWorklet inicializado @ 24kHz` - Reproducción lista
- `🎤 Captura de audio iniciada` - Micrófono activo
- `🔇 Barge-in detectado` - Interrupción exitosa
- `🛑 Deteniendo reproducción de audio` - Stop ejecutado

## 📝 Notas Técnicas

### ¿Por qué 16kHz para captura y 24kHz para reproducción?

- **16kHz (captura)**: Suficiente para voz humana (300-3400Hz rango útil), reduce ancho de banda
- **24kHz (reproducción)**: TTS de OpenAI genera @ 24kHz, mejor calidad de síntesis

### ¿Por qué AudioWorklet y no ScriptProcessor?

- `ScriptProcessorNode` está **deprecado**
- AudioWorklet corre en thread separado (no bloquea UI)
- Menor latencia y mejor rendimiento

### ¿Por qué decodificar MP3 si podría usar PCM?

- MP3 reduce ~10x el ancho de banda (1KB vs 10KB por chunk)
- `decodeAudioData()` es nativo y rápido
- TTS de OpenAI genera MP3 nativamente

### ¿Cómo se garantiza reproducción sin gaps?

1. AudioWorklet procesa en ciclos de 128 samples (~5ms @ 24kHz)
2. Cola mantiene samples pendientes
3. Si cola tiene datos, reproduce continuamente
4. Si cola vacía, reproduce silencio (0.0)
5. Nuevos chunks se agregan a la cola sin interrumpir

## 🎓 Referencias

- [Web Audio API](https://developer.mozilla.org/en-US/docs/Web/API/Web_Audio_API)
- [AudioWorklet](https://developer.mozilla.org/en-US/docs/Web/API/AudioWorklet)
- [WebSocket API](https://developer.mozilla.org/en-US/docs/Web/API/WebSocket)
- [ChatGPT Voice Mode (OpenAI)](https://openai.com/index/gpt-4o-mini/)
