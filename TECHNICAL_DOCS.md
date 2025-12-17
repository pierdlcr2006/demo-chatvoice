# Documentación Técnica - Voice Chat MVP

## 🎯 Arquitectura del Sistema

### Visión General

Este sistema implementa una conversación por voz en tiempo real utilizando WebSockets full-duplex y streaming bidireccional. El diseño está centrado en la detección precisa de voz y la capacidad de interrumpir al asistente cuando el usuario habla (barge-in).

### Componentes Principales

#### 1. VoiceConnectionHandler
**Ubicación**: `app/websocket/voice_handler.py`

**Responsabilidades**:
- Gestión del ciclo de vida de la conexión WebSocket
- Coordinación de todos los servicios (VAD, STT, Chat, TTS)
- Procesamiento del flujo principal de audio
- Manejo de mensajes de control

**Flujo de Procesamiento**:
```python
Audio Chunk Recibido
    ↓
VAD Analysis
    ↓
¿Inicio de voz?
    ↓ (sí)
    ├→ ¿Estamos hablando? → Barge-in (cancelar TTS)
    ├→ Iniciar grabación
    └→ Acumular chunks
    ↓
¿Fin de voz?
    ↓ (sí)
    ├→ STT (transcribir)
    ├→ Chat (generar respuesta)
    └→ TTS (sintetizar y enviar)
```

#### 2. ConnectionStateManager
**Ubicación**: `app/websocket/state_manager.py`

**Estados**:
- `IDLE`: Sistema inactivo
- `LISTENING`: Escuchando sin voz detectada
- `RECORDING`: Grabando voz del usuario
- `PROCESSING`: Procesando STT + Chat
- `SPEAKING`: Reproduciendo TTS
- `INTERRUPTED`: TTS interrumpido

**Características Clave**:
- Thread-safe (usa `asyncio.Lock`)
- Validación de transiciones de estado
- Gestión de tasks cancelables para TTS
- Estadísticas de sesión

**Método Crítico - handle_barge_in**:
```python
async def handle_barge_in(self) -> bool:
    """
    Maneja la interrupción del usuario
    
    1. Verifica estado SPEAKING
    2. Cancela task de TTS
    3. Transiciona a INTERRUPTED
    4. Incrementa contador
    """
```

#### 3. SileroVAD
**Ubicación**: `app/vad/silero_vad.py`

**Algoritmo de Detección**:
```python
Para cada chunk:
    1. Convertir bytes → numpy → tensor
    2. Normalizar audio [-1, 1]
    3. Obtener probabilidad de voz del modelo
    4. Comparar con threshold
    
    Si prob >= threshold:
        - Incrementar contador de voz
        - Si contador > min_speech_duration → INICIO
    
    Si prob < threshold:
        - Incrementar contador de silencio
        - Si contador > silence_duration → FIN
```

**Parámetros Críticos**:
- `threshold`: 0.5 (ajustable según ruido ambiente)
- `silence_duration_ms`: 500ms (pausa para fin de voz)
- `min_speech_duration_ms`: 300ms (evita falsos positivos)

#### 4. Servicios OpenAI

##### WhisperSTT (`app/services/stt.py`)
```python
Flujo:
    1. Recibir PCM raw
    2. Convertir a WAV (header + data)
    3. Enviar a OpenAI Whisper API
    4. Retornar transcripción
```

**Conversión PCM → WAV**:
- Header RIFF/WAVE de 44 bytes
- Metadata: 16kHz, mono, 16-bit PCM
- Append de datos PCM

##### ChatService (`app/services/chat.py`)
```python
Flujo:
    1. Mantener historial de mensajes
    2. Agregar mensaje del usuario
    3. Llamar a OpenAI Chat con streaming=True
    4. Yield tokens conforme llegan
    5. Guardar respuesta completa
    6. Limitar historial (últimos 10 mensajes)
```

**Sistema de Mensajes**:
```json
[
  {"role": "system", "content": "Eres un asistente..."},
  {"role": "user", "content": "Hola"},
  {"role": "assistant", "content": "¡Hola!"},
  ...
]
```

##### TTSService (`app/services/tts.py`)
```python
Flujo Normal:
    text → OpenAI TTS API → audio chunks → yield
    
Flujo desde Chat Streaming:
    token stream → acumular frases → TTS por frase → yield
```

**Detección de Frases**:
- Delimitadores: `.`, `!`, `?`, `\n`
- Acumula tokens hasta delimiter
- Genera TTS para frase completa
- Reduce latencia vs. esperar texto completo

**Cancelación**:
```python
async for chunk in audio_stream:
    if cancellation_token.is_set():
        break  # Detener inmediatamente
    yield chunk
```

## 🔄 Flujos Críticos

### Flujo 1: Conversación Normal

```
1. Usuario habla
   └─> VAD detecta inicio
       └─> State: LISTENING → RECORDING
           └─> Acumula chunks

2. Usuario para de hablar
   └─> VAD detecta fin (500ms silencio)
       └─> State: RECORDING → PROCESSING
           └─> STT transcribe
               └─> Chat genera respuesta (streaming)
                   └─> State: PROCESSING → SPEAKING
                       └─> TTS sintetiza (streaming)
                           └─> Envía audio al cliente
                               └─> State: SPEAKING → LISTENING
```

### Flujo 2: Barge-in (Usuario Interrumpe)

```
1. Sistema está en SPEAKING (reproduciendo TTS)
   └─> Audio TTS streaming al cliente

2. Usuario empieza a hablar
   └─> VAD detecta inicio de voz
       └─> ⚠️ BARGE-IN DETECTADO
           ├─> Cancelar TTS task
           ├─> Señalar cancellation_token
           ├─> State: SPEAKING → INTERRUPTED
           └─> Enviar evento {"type": "interrupted"}

3. Continuar con nueva grabación
   └─> State: INTERRUPTED → RECORDING
       └─> Procesar nueva solicitud del usuario
```

### Flujo 3: Manejo de Errores

```
Error en cualquier etapa
    ↓
Log del error
    ↓
Enviar evento de error al cliente
    ↓
State → LISTENING
    ↓
Sistema listo para nueva interacción
```

## 🎛️ Configuración y Tunning

### Parámetros de VAD

```python
# Para ambientes silenciosos
VAD_THRESHOLD=0.3
VAD_SILENCE_DURATION_MS=400

# Para ambientes ruidosos
VAD_THRESHOLD=0.7
VAD_SILENCE_DURATION_MS=600

# Para respuestas rápidas
VAD_SILENCE_DURATION_MS=300

# Para evitar interrupciones al pensar
VAD_SILENCE_DURATION_MS=700
```

### Parámetros de Audio

```python
# Estándar telefónico
SAMPLE_RATE=8000

# Estándar banda ancha (recomendado)
SAMPLE_RATE=16000

# Alta calidad
SAMPLE_RATE=24000
```

### Optimización de Latencia

**Latencia Total** = VAD + STT + Chat + TTS

1. **VAD**: ~30-60ms (procesamiento local)
2. **STT**: ~200-500ms (API call)
3. **Chat**: ~500-1500ms (streaming, primeros tokens)
4. **TTS**: ~200-400ms (streaming, primeros chunks)

**Total Típico**: 1-2 segundos

**Optimizaciones**:
- Usar `gpt-4o-mini` (más rápido que GPT-4)
- Usar `tts-1` (más rápido que `tts-1-hd`)
- Streaming agresivo (frases cortas)
- Pre-cargar modelo VAD

## 🔒 Consideraciones de Concurrencia

### AsyncIO y Tasks

```python
# Task principal de TTS
tts_task = asyncio.create_task(stream_tts())

# Cancelación
tts_task.cancel()

try:
    await tts_task
except asyncio.CancelledError:
    # Limpieza
    pass
```

### Race Conditions

**Problema**: Usuario habla justo cuando TTS termina

**Solución**:
```python
async with self.lock:
    # Verificación atómica de estado
    if self.state == SPEAKING:
        # Cancelar TTS
```

**Problema**: Múltiples chunks de audio simultáneos

**Solución**:
```python
# Procesamiento secuencial en handle_messages()
while True:
    data = await websocket.receive()
    await process_chunk(data)  # No en paralelo
```

## 📊 Métricas y Monitoreo

### Métricas Clave

1. **Latencia end-to-end**: Inicio de voz → Primera respuesta
2. **Tasa de interrupciones**: Barge-ins por minuto
3. **Precisión de VAD**: Falsos positivos/negativos
4. **Duración de sesión**: Tiempo total conectado

### Logging

```python
# Niveles de log
DEBUG: Detalles de VAD, chunks procesados
INFO: Eventos principales (transcripciones, respuestas)
WARNING: Interrupciones, problemas no críticos
ERROR: Fallos de servicios, excepciones
```

## 🧪 Testing

### Test de Conexión
```bash
python test_connection.py
```

### Test con Cliente
```bash
# Instalar dependencias de audio
pip install pyaudio

# Ejecutar cliente
python client_example.py
```

### Test Manual con Curl
```bash
# Health check
curl http://localhost:8000/

# WebSocket (requiere herramienta especial)
websocat ws://localhost:8000/ws/chat/voice
```

## 🚨 Troubleshooting

### Problema: VAD no detecta voz

**Diagnóstico**:
```python
# Agregar logging en silero_vad.py
logger.info(f"Speech probability: {speech_prob:.3f}")
```

**Soluciones**:
1. Reducir `VAD_THRESHOLD` a 0.3
2. Verificar formato de audio (16kHz, mono)
3. Revisar nivel de volumen del micrófono

### Problema: Barge-in no funciona

**Diagnóstico**:
```python
# Verificar estado
logger.info(f"Current state: {self.state.value}")
logger.info(f"TTS task: {self.tts_task}")
```

**Soluciones**:
1. Verificar que `tts_task` se registre correctamente
2. Confirmar que `cancellation_token` se señale
3. Revisar transiciones de estado

### Problema: Audio entrecortado

**Causas**:
- Chunks muy pequeños
- Procesamiento bloqueante
- Network buffering

**Soluciones**:
```python
# Aumentar tamaño de chunk
CHUNK_DURATION_MS=50

# Verificar no hay blocking I/O
# Todo debe ser async
```

## 🔐 Seguridad

### Validación de Input

```python
# Validar tamaño de chunks
MAX_CHUNK_SIZE = 10240  # 10KB

if len(audio_chunk) > MAX_CHUNK_SIZE:
    raise ValueError("Chunk demasiado grande")
```

### Rate Limiting

```python
# Implementar en producción
from slowapi import Limiter

limiter = Limiter(key_func=get_remote_address)

@app.websocket("/ws/chat/voice")
@limiter.limit("10/minute")
async def voice_chat(...):
    ...
```

### Secrets Management

```python
# NO hardcodear API keys
# Usar variables de entorno
import os
from dotenv import load_dotenv

load_dotenv()
api_key = os.getenv("OPENAI_API_KEY")
```

## 📈 Escalabilidad

### Bottlenecks Actuales

1. **Estado en memoria**: No persiste entre reinicios
2. **Modelo VAD**: Carga por conexión
3. **Sin balanceo de carga**: Una instancia

### Soluciones para Producción

```python
# 1. Redis para estado compartido
import aioredis

redis = await aioredis.create_redis_pool('redis://localhost')

# 2. Singleton para modelo VAD
class VADManager:
    _instance = None
    
    @classmethod
    def get_instance(cls):
        if cls._instance is None:
            cls._instance = SileroVAD()
        return cls._instance

# 3. Load balancer con sticky sessions
# Nginx config:
upstream voice_chat {
    ip_hash;  # Sticky sessions
    server backend1:8000;
    server backend2:8000;
}
```

## 🎓 Conceptos Clave

### Full-Duplex Communication
- Cliente y servidor pueden enviar datos simultáneamente
- WebSocket ideal para audio bidireccional
- No hay request/response, es streaming continuo

### Voice Activity Detection (VAD)
- Distingue voz de ruido/silencio
- Basado en features acústicas (energía, frecuencias)
- Silero VAD usa deep learning (RNN)

### Barge-in
- Usuario interrumpe al sistema
- Requiere detección en tiempo real
- Cancelación de tasks async

### Streaming vs. Batch
- **Batch**: Esperar respuesta completa (alta latencia)
- **Streaming**: Chunks incrementales (baja latencia)
- TTS streaming reduce tiempo hasta primera palabra

---

**Última actualización**: Diciembre 2025
