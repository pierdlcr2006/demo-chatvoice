"""
Integración con OpenAI para STT (Speech-to-Text)
"""
import io
import logging
from openai import AsyncOpenAI
from typing import Optional

from app.config import get_settings

logger = logging.getLogger(__name__)
settings = get_settings()


class WhisperSTT:
    """
    Cliente para transcripción de audio usando OpenAI Whisper
    """
    
    def __init__(self):
        self.client = AsyncOpenAI(api_key=settings.openai_api_key)
        self.model = settings.whisper_model
        
        logger.info(f"WhisperSTT inicializado con modelo: {self.model}")
    
    async def transcribe(self, audio_data: bytes, language: str = "es") -> Optional[str]:
        """
        Transcribe audio a texto
        
        Args:
            audio_data: Audio en formato PCM mono 16kHz
            language: Código de idioma (es, en, etc.)
            
        Returns:
            Texto transcrito o None si falla
        """
        if not audio_data or len(audio_data) == 0:
            logger.warning("Audio vacío, no se puede transcribir")
            return None
        
        try:
            # Convertir PCM a WAV (Whisper requiere formato de archivo)
            wav_data = self._pcm_to_wav(audio_data)
            
            # Crear archivo en memoria
            audio_file = io.BytesIO(wav_data)
            audio_file.name = "audio.wav"
            
            logger.debug(f"Transcribiendo {len(audio_data)} bytes de audio...")
            
            # Llamar a Whisper API
            response = await self.client.audio.transcriptions.create(
                model=self.model,
                file=audio_file,
                language=language,
                response_format="text"
            )
            
            # La respuesta es directamente el texto
            transcription = response.strip() if isinstance(response, str) else ""
            
            if transcription:
                logger.info(f"📝 Transcripción: {transcription}")
                return transcription
            else:
                logger.warning("Transcripción vacía")
                return None
                
        except Exception as e:
            logger.error(f"Error en transcripción: {e}", exc_info=True)
            return None
    
    def _pcm_to_wav(self, pcm_data: bytes) -> bytes:
        """
        Convierte PCM raw a formato WAV
        
        Args:
            pcm_data: Audio PCM mono 16kHz 16-bit
            
        Returns:
            Audio en formato WAV
        """
        import struct
        
        # Parámetros del audio
        sample_rate = settings.sample_rate
        bits_per_sample = 16
        num_channels = settings.channels
        
        # Calcular tamaños
        data_size = len(pcm_data)
        file_size = 36 + data_size
        
        # Construir header WAV
        wav_header = struct.pack(
            '<4sI4s4sIHHIIHH4sI',
            b'RIFF',
            file_size,
            b'WAVE',
            b'fmt ',
            16,  # Tamaño del fmt chunk
            1,   # PCM format
            num_channels,
            sample_rate,
            sample_rate * num_channels * bits_per_sample // 8,  # Byte rate
            num_channels * bits_per_sample // 8,  # Block align
            bits_per_sample,
            b'data',
            data_size
        )
        
        return wav_header + pcm_data
