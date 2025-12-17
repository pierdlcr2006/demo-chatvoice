# Voice Chat MVP - FastAPI

MVP técnico de conversación por voz en tiempo real que simula el comportamiento del Chat de Voz de ChatGPT, incluyendo detección de voz, streaming bidireccional e interrupción de audio (barge-in).

## 🎯 Características Principales

- **Conversación por voz natural**: Detección automática de inicio y fin de voz
- **Streaming bidireccional**: Audio en tiempo real en ambas direcciones
- **Interrupción en tiempo real (Barge-in)**: El usuario puede interrumpir al asistente mientras habla
- **VAD inteligente**: Usa Silero VAD para detección precisa de actividad de voz
- **Integración OpenAI**: STT (Whisper), Chat (GPT-4), TTS

## 🏗️ Arquitectura

```
Cliente (WebSocket)
      ↓↑
┌─────────────────────────────────────┐
│   VoiceConnectionHandler            │
│                                     │
│  ┌──────────────────────────────┐  │
│  │  ConnectionStateManager      │  │
│  │  (Control de estado)         │  │
│  └──────────────────────────────┘  │
│                                     │
│  ┌──────────────────────────────┐  │
│  │  SileroVAD                   │  │
│  │  (Detección de voz)          │  │
│  └──────────────────────────────┘  │
│                                     │
│  ┌──────────────────────────────┐  │
│  │  WhisperSTT → ChatService    │  │
│  │  → TTSService                │  │
│  └──────────────────────────────┘  │
└─────────────────────────────────────┘
```

## 🔄 Flujo de Audio (Crítico)

1. **Cliente envía audio** → Chunks continuos (PCM mono 16kHz)
2. **VAD analiza cada chunk**
3. **Detección de INICIO de voz**:
   - Si sistema está SPEAKING → **CANCELA TTS** (barge-in)
   - Inicia buffer de grabación
4. **Mientras hay VOZ**: Acumula chunks
5. **Detección de FIN de voz** (silencio):
   - Envía audio a **STT** (Whisper)
   - Procesa **Chat** (streaming)
   - Genera **TTS** (streaming)
6. **En cualquier momento**: Nueva voz del usuario → Detiene TTS

## 📋 Estados de la Conversación

```
IDLE → LISTENING → RECORDING → PROCESSING → SPEAKING
                      ↑                         ↓
                      ←──── INTERRUPTED ────────
```

## 🚀 Instalación

### Prerrequisitos

- Python 3.10+
- OpenAI API Key

### Configuración

1. **Clonar/crear el proyecto**:
```bash
cd /Users/pierodev/Desktop/fastapi
```

2. **Crear entorno virtual**:
```bash
python -m venv venv
source venv/bin/activate  # macOS/Linux
```

3. **Instalar dependencias**:
```bash
pip install -r requirements.txt
```

4. **Configurar variables de entorno**:
```bash
cp .env.example .env
# Editar .env y agregar tu OPENAI_API_KEY
```

## ▶️ Ejecución

```bash
# Activar entorno virtual
source venv/bin/activate

# Ejecutar servidor
python main.py
```

El servidor estará disponible en: `http://localhost:8000`

## 🔌 API WebSocket

### Endpoint Principal

```
ws://localhost:8000/ws/chat/voice
```

### Protocolo

**Entrada (Cliente → Servidor)**:
- **Audio chunks**: Binario (PCM mono, 16kHz, 16-bit)
- **Mensajes de control**: JSON text
  ```json
  {"type": "ping"}
  {"type": "reset"}
  {"type": "get_stats"}
  ```

**Salida (Servidor → Cliente)**:
- **Audio chunks**: Binario (audio TTS)
- **Eventos**: JSON text
  ```json
  {"type": "connected", "message": "..."}
  {"type": "recording_started"}
  {"type": "recording_ended"}
  {"type": "transcription", "text": "..."}
  {"type": "speaking_started"}
  {"type": "speaking_ended"}
  {"type": "interrupted", "message": "..."}
  {"type": "error", "message": "..."}
  ```

## 📁 Estructura del Proyecto

```
fastapi/
├── main.py                      # Aplicación FastAPI principal
├── app/
│   ├── __init__.py
│   ├── config.py               # Configuración del sistema
│   ├── models/
│   │   ├── __init__.py
│   │   └── state.py            # Estados de conversación
│   ├── vad/
│   │   ├── __init__.py
│   │   └── silero_vad.py       # Detección de voz
│   ├── services/
│   │   ├── __init__.py
│   │   ├── stt.py              # Speech-to-Text (Whisper)
│   │   ├── chat.py             # Chat con OpenAI
│   │   └── tts.py              # Text-to-Speech
│   └── websocket/
│       ├── __init__.py
│       ├── state_manager.py    # Gestor de estado + barge-in
│       └── voice_handler.py    # Handler principal WebSocket
├── requirements.txt
├── .env.example
├── .gitignore
└── README.md
```

## 🎛️ Configuración Avanzada

### Variables de Entorno

```env
# OpenAI
OPENAI_API_KEY=sk-...           # REQUERIDO
OPENAI_MODEL=gpt-4o-mini        # Modelo de chat
WHISPER_MODEL=whisper-1         # Modelo STT
TTS_MODEL=tts-1                 # Modelo TTS
TTS_VOICE=alloy                 # Voz (alloy, echo, fable, onyx, nova, shimmer)

# Audio
SAMPLE_RATE=16000               # Frecuencia de muestreo
CHANNELS=1                      # Mono
CHUNK_DURATION_MS=30            # Duración de chunks

# VAD (Voice Activity Detection)
VAD_THRESHOLD=0.5               # Umbral de confianza (0.0-1.0)
VAD_SILENCE_DURATION_MS=500     # Silencio para fin de voz
MIN_SPEECH_DURATION_MS=300      # Duración mínima de voz válida
```

## 🧪 Testing

### Test Básico con websocat

```bash
# Instalar websocat
brew install websocat  # macOS

# Conectar al WebSocket
websocat ws://localhost:8000/ws/chat/voice
```

### Cliente Python de Ejemplo

```python
import asyncio
import websockets
import pyaudio

async def voice_chat():
    uri = "ws://localhost:8000/ws/chat/voice"
    
    async with websockets.connect(uri) as websocket:
        # Configurar PyAudio
        p = pyaudio.PyAudio()
        stream = p.open(
            format=pyaudio.paInt16,
            channels=1,
            rate=16000,
            input=True,
            frames_per_buffer=480  # 30ms chunks
        )
        
        # Enviar audio
        while True:
            audio_chunk = stream.read(480)
            await websocket.send(audio_chunk)
            
            # Recibir respuestas
            response = await websocket.recv()
            # Procesar respuesta...

asyncio.run(voice_chat())
```

## 🔧 Componentes Clave

### 1. SileroVAD
Detecta inicio y fin de voz en tiempo real usando el modelo Silero VAD.

### 2. ConnectionStateManager
Gestiona transiciones de estado y maneja interrupciones (barge-in).

### 3. VoiceConnectionHandler
Coordina todo el flujo: VAD → STT → Chat → TTS.

### 4. Servicios OpenAI
- **WhisperSTT**: Transcripción de audio
- **ChatService**: Generación de respuestas (streaming)
- **TTSService**: Síntesis de voz (streaming, cancelable)

## 🎯 Casos de Uso del Barge-In

1. **Usuario interrumpe respuesta larga**:
   - Sistema: "La capital de Francia es París, que está ubicada en el norte del país y es famosa por..."
   - Usuario: "¿Y de España?" ← **INTERRUPCIÓN**
   - Sistema: *Cancela TTS* → Procesa nueva pregunta

2. **Corrección inmediata**:
   - Sistema: "Voy a explicarte sobre Python..."
   - Usuario: "No, JavaScript" ← **INTERRUPCIÓN**
   - Sistema: *Cancela y procesa nueva petición*

## 📊 Logging

El sistema genera logs detallados:
- `🎤` Inicio de voz detectado
- `🔇` Fin de voz detectado
- `📝` Transcripción realizada
- `💬` Mensaje del usuario
- `🤖` Respuesta del asistente
- `🔊` Generación de TTS
- `⚠️` Interrupciones (barge-in)

## ⚠️ Limitaciones del MVP

Este es un **MVP técnico**, NO incluye:
- ❌ Autenticación de usuarios
- ❌ Base de datos
- ❌ Memoria persistente entre sesiones
- ❌ Múltiples usuarios concurrentes (sin aislamiento)
- ❌ Métricas de producción
- ❌ Rate limiting

## 🚀 Próximos Pasos (Post-MVP)

1. **Persistencia**: Redis para historial de conversaciones
2. **Autenticación**: JWT tokens
3. **Métricas**: Prometheus + Grafana
4. **Escalabilidad**: Docker + Kubernetes
5. **Testing**: Pytest con casos de barge-in
6. **UI**: Cliente web con WebAudio API

## 📝 Notas Técnicas

- **Audio Format**: PCM mono 16kHz 16-bit (raw)
- **Chunk Size**: 30ms (480 samples @ 16kHz)
- **Latencia**: <500ms end-to-end (típica)
- **Concurrencia**: AsyncIO con tasks cancelables
- **Barge-in**: Basado en eventos de cancelación

## 🐛 Troubleshooting

### Error: "Modelo VAD no inicializado"
```bash
# Forzar descarga del modelo Silero
python -c "import torch; torch.hub.load('snakers4/silero-vad', 'silero_vad', force_reload=True)"
```

### Error: OpenAI API Key
Verificar que `.env` tenga la key correcta:
```bash
cat .env | grep OPENAI_API_KEY
```

### Audio no se detecta
Ajustar `VAD_THRESHOLD` en `.env` (probar 0.3 - 0.7)

## 📄 Licencia

MIT License - Proyecto de prueba técnica

## 👨‍💻 Autor

Desarrollador Backend Senior - FastAPI + WebSockets + AI

---

**¡Listo para probar conversación de voz natural con barge-in en tiempo real!** 🎙️✨
