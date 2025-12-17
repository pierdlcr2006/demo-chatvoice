"""
FastAPI Voice Chat MVP - Conversación por voz con streaming e interrupción en tiempo real
"""
from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
import logging

from app.websocket.voice_handler import VoiceConnectionHandler

# Configurar logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)

logger = logging.getLogger(__name__)

app = FastAPI(
    title="Voice Chat MVP",
    description="Conversación por voz en tiempo real con detección de interrupciones",
    version="1.0.0"
)

# CORS para desarrollo
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/")
async def root():
    """Health check"""
    return {
        "status": "ok",
        "service": "Voice Chat MVP",
        "websocket_endpoint": "/ws/chat/voice"
    }


@app.websocket("/ws/chat/voice")
async def websocket_voice_chat(websocket: WebSocket):
    """
    WebSocket endpoint para conversación por voz en tiempo real
    
    Flujo:
    1. Cliente envía audio chunks (PCM mono, 16kHz)
    2. Backend detecta voz con silero_vad
    3. Procesa con STT → Chat → TTS
    4. Detecta interrupciones (barge-in) y cancela TTS
    """
    handler = VoiceConnectionHandler(websocket)
    
    try:
        await handler.connect()
        logger.info("Nueva conexión WebSocket establecida")
        
        # Procesar mensajes del cliente
        await handler.handle_messages()
        
    except WebSocketDisconnect:
        logger.info("Cliente desconectado (WebSocketDisconnect)")
    except RuntimeError as e:
        if "disconnect" in str(e).lower():
            logger.info("Cliente desconectado (RuntimeError)")
        else:
            logger.error(f"Error en WebSocket: {e}", exc_info=True)
    except Exception as e:
        logger.error(f"Error en WebSocket: {e}", exc_info=True)
    finally:
        await handler.disconnect()
        logger.info("Conexión cerrada")


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(
        "main:app",
        host="0.0.0.0",
        port=8000,
        reload=True,
        log_level="info"
    )
