"""
Integración con OpenAI TTS (Text-to-Speech streaming)
"""
import asyncio
import logging
from typing import AsyncGenerator, Optional
from openai import AsyncOpenAI

from app.config import get_settings

logger = logging.getLogger(__name__)
settings = get_settings()


class TTSService:
    """
    Cliente para síntesis de voz usando OpenAI TTS (streaming)
    """
    
    def __init__(self):
        self.client = AsyncOpenAI(api_key=settings.openai_api_key)
        self.model = settings.tts_model
        self.voice = settings.tts_voice
        
        logger.info(f"TTSService inicializado: {self.model} / {self.voice}")
    
    async def generate_speech_stream(
        self,
        text: str,
        cancellation_token: Optional[asyncio.Event] = None
    ) -> AsyncGenerator[bytes, None]:
        """
        Genera audio a partir de texto en streaming
        
        Args:
            text: Texto a sintetizar
            cancellation_token: Evento para cancelar la generación
            
        Yields:
            Chunks de audio en formato PCM/MP3
        """
        if not text or not text.strip():
            logger.warning("Texto vacío, no se puede sintetizar")
            return
        
        try:
            logger.info(f"🔊 Generando TTS: {text[:100]}...")
            
            # Generar audio en streaming
            # Usar MP3 en lugar de PCM para mejor compatibilidad con Web Audio API
            async with self.client.audio.speech.with_streaming_response.create(
                model=self.model,
                voice=self.voice,
                input=text,
                response_format="mp3",  # MP3 para compatibilidad con navegadores
                speed=1.0
            ) as response:
                
                # Stream de chunks de audio
                async for chunk in response.iter_bytes(chunk_size=4096):
                    # Verificar cancelación ANTES de procesar el chunk
                    if cancellation_token and cancellation_token.is_set():
                        logger.warning("⚠️ TTS cancelado por barge-in (generate_speech_stream)")
                        return  # Salir completamente del generador
                    
                    if chunk:
                        yield chunk
                        
                        # Verificar cancelación DESPUÉS de yield también
                        if cancellation_token and cancellation_token.is_set():
                            logger.warning("⚠️ TTS cancelado después de yield")
                            return
            
            logger.debug("TTS completado exitosamente")
            
        except asyncio.CancelledError:
            logger.warning("TTS task cancelada")
            raise
        except Exception as e:
            logger.error(f"Error en TTS streaming: {e}", exc_info=True)
    
    async def generate_speech_from_stream(
        self,
        text_stream: AsyncGenerator[str, None],
        cancellation_token: Optional[asyncio.Event] = None
    ) -> AsyncGenerator[bytes, None]:
        """
        Genera audio a partir de un stream de texto (chat streaming)
        
        Esta función acumula tokens hasta formar frases completas,
        luego genera el audio para cada frase.
        
        Args:
            text_stream: Stream de tokens de texto
            cancellation_token: Evento para cancelar la generación
            
        Yields:
            Chunks de audio
        """
        sentence_buffer = ""
        sentence_delimiters = {'.', '!', '?', '\n'}
        
        try:
            async for token in text_stream:
                # Verificar cancelación al inicio del loop
                if cancellation_token and cancellation_token.is_set():
                    logger.warning("⚠️ Cancelación detectada en stream de texto")
                    return  # Salir completamente
                
                sentence_buffer += token
                
                # Verificar si completamos una frase
                if any(delimiter in token for delimiter in sentence_delimiters):
                    # Limpiar y procesar frase
                    sentence = sentence_buffer.strip()
                    
                    if sentence:
                        # Generar audio para esta frase
                        async for audio_chunk in self.generate_speech_stream(
                            sentence,
                            cancellation_token
                        ):
                            yield audio_chunk
                    
                    sentence_buffer = ""
            
            # Procesar texto restante
            if sentence_buffer.strip() and not (
                cancellation_token and cancellation_token.is_set()
            ):
                async for audio_chunk in self.generate_speech_stream(
                    sentence_buffer.strip(),
                    cancellation_token
                ):
                    yield audio_chunk
                    
        except asyncio.CancelledError:
            logger.warning("TTS from stream cancelado")
            raise
        except Exception as e:
            logger.error(f"Error en TTS from stream: {e}", exc_info=True)
