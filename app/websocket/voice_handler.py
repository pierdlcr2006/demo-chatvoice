"""
Handler principal del WebSocket para conversación por voz
"""
import asyncio
import json
import logging
from fastapi import WebSocket
from typing import Optional

from app.config import get_settings
from app.models.state import ConversationState
from app.websocket.state_manager import ConnectionStateManager
from app.vad.silero_vad import SileroVAD
from app.services.stt import WhisperSTT
from app.services.chat import ChatService
from app.services.tts import TTSService

logger = logging.getLogger(__name__)
settings = get_settings()


class VoiceConnectionHandler:
    """
    Gestor principal de la conexión WebSocket para voz
    
    Coordina:
    - VAD (detección de voz)
    - STT (transcripción)
    - Chat (generación de respuesta)
    - TTS (síntesis de voz)
    - Barge-in (interrupciones)
    """
    
    def __init__(self, websocket: WebSocket):
        self.websocket = websocket
        self.state_manager = ConnectionStateManager()
        
        # Servicios
        self.vad: Optional[SileroVAD] = None
        self.stt: Optional[WhisperSTT] = None
        self.chat: Optional[ChatService] = None
        self.tts: Optional[TTSService] = None
        
        # Control de cancelación para TTS
        self.tts_cancellation = asyncio.Event()
        
        logger.info("VoiceConnectionHandler inicializado")
    
    async def connect(self):
        """Acepta la conexión WebSocket e inicializa servicios"""
        await self.websocket.accept()
        
        # Inicializar servicios
        logger.info("Inicializando servicios...")
        
        self.vad = SileroVAD(
            threshold=settings.vad_threshold,
            sample_rate=settings.sample_rate,
            silence_duration_ms=settings.vad_silence_duration_ms,
            min_speech_duration_ms=settings.min_speech_duration_ms
        )
        
        self.stt = WhisperSTT()
        self.chat = ChatService()
        self.tts = TTSService()
        
        # Transicionar a estado LISTENING
        await self.state_manager.transition_to(
            ConversationState.LISTENING,
            "conexión establecida"
        )
        
        # Enviar mensaje de bienvenida
        await self._send_event({
            "type": "connected",
            "message": "Conexión establecida. Puedes empezar a hablar."
        })
        
        logger.info("✅ Servicios inicializados, listo para recibir audio")
    
    async def disconnect(self):
        """Limpia recursos al desconectar"""
        await self.state_manager.reset()
        
        # Mostrar estadísticas
        stats = self.state_manager.get_stats()
        logger.info(f"Estadísticas de sesión: {stats}")
    
    async def handle_messages(self):
        """Loop principal para procesar mensajes del cliente"""
        try:
            while True:
                # Recibir datos del cliente
                data = await self.websocket.receive()
                
                # Verificar si es un mensaje de desconexión
                if data.get("type") == "websocket.disconnect":
                    logger.info("Cliente solicitó desconexión")
                    break
                
                # Procesar según el tipo de mensaje
                if "bytes" in data:
                    # Audio chunk
                    await self._handle_audio_chunk(data["bytes"])
                elif "text" in data:
                    # Mensaje de control
                    await self._handle_control_message(data["text"])
                    
        except RuntimeError as e:
            if "disconnect" in str(e).lower():
                logger.info("Cliente desconectado")
            else:
                logger.error(f"Error en handle_messages: {e}", exc_info=True)
                raise
        except Exception as e:
            logger.error(f"Error en handle_messages: {e}", exc_info=True)
            raise
    
    async def _handle_audio_chunk(self, audio_chunk: bytes):
        """
        Procesa un chunk de audio del cliente
        
        Flow crítico:
        1. Analizar con VAD
        2. Detectar inicio de voz → iniciar grabación (y cancelar TTS si está hablando)
        3. Acumular audio mientras hay voz
        4. Detectar fin de voz → procesar STT → Chat → TTS
        """
        if not audio_chunk:
            return
        
        # Analizar con VAD
        vad_result = self.vad.process_chunk(audio_chunk)
        
        # DETECCIÓN DE INICIO DE VOZ
        if vad_result["speech_started"]:
            logger.info("🎤 Inicio de voz detectado")
            
            # Si estamos hablando, INTERRUMPIR (barge-in)
            if await self.state_manager.is_speaking():
                interrupted = await self.state_manager.handle_barge_in()
                
                if interrupted:
                    # Señalar cancelación de TTS INMEDIATAMENTE
                    self.tts_cancellation.set()
                    
                    logger.warning("🛑 BARGE-IN DETECTADO - Cancelando TTS inmediatamente")
                    
                    # Notificar al cliente para que pare el audio
                    await self._send_event({
                        "type": "interrupted",
                        "message": "TTS interrumpido por el usuario"
                    })
                    
                    await self._send_event({
                        "type": "streaming_stopped",
                        "reason": "barge_in_detected"
                    })
                    
                    logger.warning("🛑 BARGE-IN DETECTADO - Cancelando TTS inmediatamente")
                    
                    # Notificar al cliente PRIMERO para que pare el audio
                    await self._send_event({
                        "type": "interrupted",
                        "message": "TTS interrumpido por el usuario"
                    })
                    
                    await self._send_event({
                        "type": "streaming_stopped",
                        "reason": "barge_in_detected"
                    })
            
            # Iniciar grabación
            await self.state_manager.start_recording()
            await self._send_event({"type": "recording_started"})
        
        # ACUMULAR AUDIO SI ESTAMOS GRABANDO
        if await self.state_manager.is_recording():
            if vad_result["is_currently_speaking"]:
                await self.state_manager.add_audio_chunk(audio_chunk)
        
        # DETECCIÓN DE FIN DE VOZ
        if vad_result["speech_ended"]:
            logger.info("🔇 Fin de voz detectado")
            
            # Obtener audio grabado
            recorded_audio = await self.state_manager.get_recorded_audio()
            
            # Verificar que haya suficiente audio (mínimo 1KB)
            if not recorded_audio or len(recorded_audio) < 1024:
                logger.warning(f"Audio muy corto: {len(recorded_audio) if recorded_audio else 0} bytes, ignorando")
                await self.state_manager.transition_to(
                    ConversationState.LISTENING,
                    "audio insuficiente"
                )
                return
            
            # Notificar fin de grabación
            await self._send_event({"type": "recording_ended"})
            
            # Procesar el audio
            await self._process_user_audio(recorded_audio)
    
    async def _process_user_audio(self, audio_data: bytes):
        """
        Procesa el audio del usuario: STT → Chat → TTS
        """
        try:
            # Transicionar a PROCESSING
            await self.state_manager.transition_to(
                ConversationState.PROCESSING,
                "procesando voz del usuario"
            )
            
            await self._send_event({"type": "processing_started"})
            
            # 1. STT - Transcribir audio
            logger.info("Transcribiendo audio...")
            transcription = await self.stt.transcribe(audio_data)
            
            if not transcription:
                logger.warning("No se pudo transcribir el audio")
                await self._send_event({
                    "type": "error",
                    "message": "No pude entender lo que dijiste"
                })
                await self.state_manager.transition_to(
                    ConversationState.LISTENING,
                    "transcripción fallida"
                )
                return
            
            # Enviar transcripción al cliente
            await self._send_event({
                "type": "transcription",
                "text": transcription
            })
            
            # 2. Chat - Generar respuesta
            logger.info("Generando respuesta del chat...")
            
            # Resetear cancelación de TTS
            self.tts_cancellation.clear()
            
            # Transicionar a SPEAKING
            await self.state_manager.transition_to(
                ConversationState.SPEAKING,
                "iniciando TTS"
            )
            
            await self._send_event({"type": "speaking_started"})
            
            # 3. TTS - Convertir respuesta a audio y enviar
            # Crear task para poder cancelarlo
            tts_task = asyncio.create_task(
                self._stream_tts_response(transcription)
            )
            
            # Registrar task en state manager
            self.state_manager.set_tts_task(tts_task)
            
            try:
                await tts_task
            except asyncio.CancelledError:
                logger.warning("TTS task fue cancelada (barge-in)")
                # Ya manejado en handle_barge_in
            finally:
                self.state_manager.clear_tts_task()
            
            # Si completamos sin interrupciones, volver a LISTENING
            current_state = await self.state_manager.get_state()
            
            if current_state == ConversationState.SPEAKING:
                await self.state_manager.transition_to(
                    ConversationState.LISTENING,
                    "TTS completado"
                )
                await self._send_event({"type": "speaking_ended"})
            elif current_state == ConversationState.INTERRUPTED:
                # Hubo interrupción, transicionar a RECORDING
                await self.state_manager.transition_to(
                    ConversationState.LISTENING,
                    "post-interrupción"
                )
            
            # Incrementar contador de turnos
            self.state_manager.total_turns += 1
            
        except Exception as e:
            logger.error(f"Error procesando audio del usuario: {e}", exc_info=True)
            await self._send_event({
                "type": "error",
                "message": "Error procesando tu mensaje"
            })
            await self.state_manager.transition_to(
                ConversationState.LISTENING,
                "error en procesamiento"
            )
    
    async def _stream_tts_response(self, user_message: str):
        """
        Genera respuesta del chat y la convierte a audio en streaming
        """
        try:
            # Generar respuesta del chat en streaming
            chat_stream = self.chat.chat_stream(user_message)
            
            # Convertir stream de texto a stream de audio
            audio_stream = self.tts.generate_speech_from_stream(
                chat_stream,
                cancellation_token=self.tts_cancellation
            )
            
            # Enviar chunks de audio al cliente
            chunk_count = 0
            
            async for audio_chunk in audio_stream:
                # Verificar si fue cancelado ANTES de enviar
                if self.tts_cancellation.is_set():
                    logger.warning(f"🛑 TTS CANCELADO - Deteniendo envío (enviados {chunk_count} chunks)")
                    await self._send_event({
                        "type": "streaming_stopped",
                        "reason": "interrupted"
                    })
                    return  # Salir completamente
                
                # Enviar audio al cliente
                try:
                    await self.websocket.send_bytes(audio_chunk)
                    chunk_count += 1
                except Exception as e:
                    logger.error(f"Error enviando chunk: {e}")
                    return
                
                # Verificar cancelación después del envío también
                if self.tts_cancellation.is_set():
                    logger.warning(f"🛑 TTS CANCELADO después de chunk {chunk_count}")
                    await self._send_event({
                        "type": "streaming_stopped",
                        "reason": "interrupted"
                    })
                    return  # Salir completamente
            
            if not self.tts_cancellation.is_set():
                logger.info(f"TTS streaming completado: {chunk_count} chunks enviados")
            else:
                logger.info(f"TTS streaming interrumpido: {chunk_count} chunks enviados")
            
        except asyncio.CancelledError:
            logger.warning("TTS streaming cancelado")
            raise
        except Exception as e:
            logger.error(f"Error en TTS streaming: {e}", exc_info=True)
            raise
    
    async def _handle_control_message(self, message: str):
        """Procesa mensajes de control del cliente"""
        try:
            data = json.loads(message)
            msg_type = data.get("type")
            
            if msg_type == "ping":
                await self._send_event({"type": "pong"})
            
            elif msg_type == "reset":
                logger.info("Reset solicitado por el cliente")
                await self.state_manager.reset()
                self.vad.reset()
                self.chat.reset_conversation()
                await self._send_event({"type": "reset_complete"})
            
            elif msg_type == "get_stats":
                stats = self.state_manager.get_stats()
                await self._send_event({"type": "stats", "data": stats})
            
            else:
                logger.warning(f"Tipo de mensaje desconocido: {msg_type}")
                
        except json.JSONDecodeError:
            logger.error(f"Mensaje JSON inválido: {message}")
        except Exception as e:
            logger.error(f"Error procesando mensaje de control: {e}")
    
    async def _send_event(self, event: dict):
        """Envía un evento de control al cliente"""
        try:
            await self.websocket.send_text(json.dumps(event))
        except Exception as e:
            logger.error(f"Error enviando evento: {e}")
