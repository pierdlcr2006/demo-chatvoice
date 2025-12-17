# Estructura del Proyecto - Voice Chat MVP

```
fastapi/
│
├── main.py                          # Aplicación FastAPI principal
│                                    # - Endpoint WebSocket /ws/chat/voice
│                                    # - Health check endpoint /
│
├── app/                             # Paquete principal de la aplicación
│   ├── __init__.py
│   ├── config.py                    # Configuración (Settings con pydantic)
│   │
│   ├── models/                      # Modelos de datos
│   │   ├── __init__.py
│   │   └── state.py                 # ConversationState (Enum de estados)
│   │
│   ├── vad/                         # Voice Activity Detection
│   │   ├── __init__.py
│   │   └── silero_vad.py           # Implementación de Silero VAD
│   │                                # - Detección de inicio/fin de voz
│   │                                # - Filtrado de ruido
│   │
│   ├── services/                    # Servicios de integración
│   │   ├── __init__.py
│   │   ├── stt.py                  # WhisperSTT (OpenAI Speech-to-Text)
│   │   ├── chat.py                 # ChatService (OpenAI Chat con streaming)
│   │   └── tts.py                  # TTSService (OpenAI Text-to-Speech streaming)
│   │
│   └── websocket/                   # Gestión de WebSocket
│       ├── __init__.py
│       ├── state_manager.py        # ConnectionStateManager
│       │                            # - Control de estados
│       │                            # - Barge-in (interrupciones)
│       │                            # - Buffer de audio
│       │
│       └── voice_handler.py        # VoiceConnectionHandler
│                                    # - Orquestación del flujo completo
│                                    # - Procesamiento de audio chunks
│                                    # - Coordinación VAD → STT → Chat → TTS
│
├── requirements.txt                 # Dependencias de Python
│                                    # - fastapi, uvicorn
│                                    # - openai, torch, numpy
│                                    # - websockets
│
├── .env.example                     # Template de variables de entorno
├── .env                            # Variables de entorno (gitignored)
├── .gitignore                      # Archivos ignorados por git
│
├── setup.sh                        # Script de instalación automática
│                                    # - Crea venv
│                                    # - Instala dependencias
│                                    # - Precarga modelo VAD
│
├── client_example.py               # Cliente de prueba con PyAudio
│                                    # - Envía audio del micrófono
│                                    # - Reproduce respuestas TTS
│
├── test_connection.py              # Test simple de WebSocket
│                                    # - Verifica conectividad
│                                    # - Prueba ping/pong
│
├── README.md                       # Documentación principal
│                                    # - Instalación
│                                    # - Uso
│                                    # - API WebSocket
│
├── TECHNICAL_DOCS.md               # Documentación técnica detallada
│                                    # - Arquitectura
│                                    # - Flujos
│                                    # - Troubleshooting
│
└── ARCHITECTURE.md                 # Diagramas de arquitectura
                                     # - Diagrama de componentes
                                     # - Diagrama de secuencia
                                     # - Formato de datos


ARCHIVOS CLAVE POR FUNCIONALIDAD:
═══════════════════════════════════

🎤 Detección de Voz (VAD):
   └── app/vad/silero_vad.py

🎯 Gestión de Estado:
   ├── app/models/state.py
   └── app/websocket/state_manager.py

🌐 WebSocket & Coordinación:
   └── app/websocket/voice_handler.py

🤖 Servicios de IA:
   ├── app/services/stt.py          (Whisper)
   ├── app/services/chat.py         (GPT)
   └── app/services/tts.py          (TTS)

⚙️  Configuración:
   ├── app/config.py
   └── .env

🚀 Punto de Entrada:
   └── main.py

🧪 Testing:
   ├── client_example.py
   └── test_connection.py


FLUJO DE EJECUCIÓN:
══════════════════

1. main.py
   └─► VoiceConnectionHandler
       ├─► SileroVAD (detecta voz)
       ├─► ConnectionStateManager (gestiona estados)
       └─► Servicios OpenAI
           ├─► WhisperSTT (transcribe)
           ├─► ChatService (genera respuesta)
           └─► TTSService (sintetiza audio)


DEPENDENCIAS PRINCIPALES:
═════════════════════════

FastAPI + Uvicorn    → Framework web
WebSockets           → Comunicación bidireccional
PyTorch + Silero     → Detección de voz
OpenAI SDK           → STT, Chat, TTS
NumPy                → Procesamiento de audio
Pydantic             → Configuración y validación
```
