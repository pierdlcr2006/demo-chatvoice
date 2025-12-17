"""
Voice Activity Detection usando Silero VAD
"""
import torch
import numpy as np
from typing import Optional
import logging

logger = logging.getLogger(__name__)


class SileroVAD:
    """
    Detector de actividad de voz usando Silero VAD
    
    Detecta:
    - Inicio de voz
    - Continuidad de voz
    - Fin de voz (silencio prolongado)
    """
    
    def __init__(
        self,
        threshold: float = 0.5,
        sample_rate: int = 16000,
        silence_duration_ms: int = 500,
        min_speech_duration_ms: int = 300
    ):
        """
        Args:
            threshold: Umbral de confianza (0.0 - 1.0)
            sample_rate: Frecuencia de muestreo en Hz
            silence_duration_ms: Silencio necesario para considerar fin de voz
            min_speech_duration_ms: Duración mínima de voz válida
        """
        self.threshold = threshold
        self.sample_rate = sample_rate
        self.silence_duration_ms = silence_duration_ms
        self.min_speech_duration_ms = min_speech_duration_ms
        
        # Estado interno
        self.is_speaking = False
        self.silence_chunks = 0
        self.speech_chunks = 0
        self.total_speech_duration_ms = 0  # Duración total acumulada
        
        # Cargar modelo
        self.model: Optional[torch.nn.Module] = None
        self._load_model()
        
    def _load_model(self):
        """Carga el modelo Silero VAD"""
        try:
            logger.info("Cargando modelo Silero VAD...")
            self.model, utils = torch.hub.load(
                repo_or_dir='snakers4/silero-vad',
                model='silero_vad',
                force_reload=False,
                onnx=False  # Usar PyTorch en lugar de ONNX para mejor compatibilidad
            )
            
            self.get_speech_timestamps = utils[0]
            
            logger.info("Modelo Silero VAD cargado exitosamente")
        except Exception as e:
            logger.error(f"Error cargando Silero VAD: {e}")
            raise
    
    def process_chunk(self, audio_chunk: bytes) -> dict:
        """
        Procesa un chunk de audio y detecta actividad de voz
        
        Args:
            audio_chunk: Audio en formato PCM mono 16kHz
            
        Returns:
            dict con:
                - is_speech: bool - si hay voz en este chunk
                - speech_started: bool - si la voz acaba de comenzar
                - speech_ended: bool - si la voz acaba de terminar
                - confidence: float - nivel de confianza
        """
        if self.model is None:
            raise RuntimeError("Modelo VAD no inicializado")
        
        try:
            # Convertir bytes a numpy array
            audio_int16 = np.frombuffer(audio_chunk, dtype=np.int16)
            
            # Normalizar a float32 [-1, 1]
            audio_float32 = audio_int16.astype(np.float32) / 32768.0
            
            # Silero VAD requiere exactamente 512 samples para 16kHz
            required_samples = 512
            
            # Si el chunk es más grande, procesarlo en ventanas de 512
            if len(audio_float32) > required_samples:
                # Procesar solo los primeros 512 samples
                audio_float32 = audio_float32[:required_samples]
            elif len(audio_float32) < required_samples:
                # Pad con ceros si es más pequeño
                audio_float32 = np.pad(audio_float32, (0, required_samples - len(audio_float32)))
            
            # Convertir a tensor
            audio_tensor = torch.from_numpy(audio_float32)
            
            # Obtener probabilidad de voz
            with torch.no_grad():
                speech_prob = self.model(audio_tensor, self.sample_rate).item()
            
            # Determinar si hay voz
            is_speech = speech_prob >= self.threshold
            
            # Detectar transiciones
            speech_started = False
            speech_ended = False
            
            if is_speech:
                self.silence_chunks = 0
                self.speech_chunks += 1
                
                # Acumular duración de voz
                if self.is_speaking:
                    self.total_speech_duration_ms += 32  # Cada chunk son 32ms
                
                # Detectar inicio de voz
                if not self.is_speaking:
                    # Verificar duración mínima antes de confirmar
                    if self.speech_chunks >= self._ms_to_chunks(self.min_speech_duration_ms):
                        self.is_speaking = True
                        speech_started = True
                        self.total_speech_duration_ms = self.speech_chunks * 32
                        logger.debug("🎤 Inicio de voz detectado")
            else:
                self.speech_chunks = 0
                
                # Detectar fin de voz
                if self.is_speaking:
                    self.silence_chunks += 1
                    silence_ms = self._chunks_to_ms(self.silence_chunks)
                    
                    if silence_ms >= self.silence_duration_ms:
                        # VALIDACIÓN EXTRA: Verificar que hubo suficiente voz acumulada
                        # Esto filtra ruidos breves que pasan el threshold
                        if self.total_speech_duration_ms >= self.min_speech_duration_ms:
                            self.is_speaking = False
                            speech_ended = True
                            self.silence_chunks = 0
                            logger.debug(f"🔇 Fin de voz detectado ({self.total_speech_duration_ms}ms de voz)")
                            self.total_speech_duration_ms = 0
                        else:
                            # No hubo suficiente voz, descartar como ruido
                            logger.debug(f"⚠️ Voz descartada (solo {self.total_speech_duration_ms}ms)")
                            self.is_speaking = False
                            self.silence_chunks = 0
                            self.total_speech_duration_ms = 0
                            # NO marcar como speech_ended para evitar procesamiento
            
            return {
                "is_speech": is_speech,
                "speech_started": speech_started,
                "speech_ended": speech_ended,
                "confidence": speech_prob,
                "is_currently_speaking": self.is_speaking
            }
            
        except Exception as e:
            logger.error(f"Error procesando chunk VAD: {e}")
            return {
                "is_speech": False,
                "speech_started": False,
                "speech_ended": False,
                "confidence": 0.0,
                "is_currently_speaking": self.is_speaking
            }
    
    def reset(self):
        """Reinicia el estado del detector"""
        self.is_speaking = False
        self.silence_chunks = 0
        self.speech_chunks = 0
        self.total_speech_duration_ms = 0
        logger.debug("Estado VAD reiniciado")
    
    def _ms_to_chunks(self, ms: int) -> int:
        """Convierte milisegundos a número de chunks"""
        # 512 samples @ 16kHz = 32ms por chunk
        return ms // 32
    
    def _chunks_to_ms(self, chunks: int) -> int:
        """Convierte número de chunks a milisegundos"""
        return chunks * 32
