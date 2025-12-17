"""
Gestor de estado de la conexión WebSocket con soporte para barge-in
"""
import asyncio
from typing import Optional, List
import logging
from datetime import datetime

from app.models.state import ConversationState

logger = logging.getLogger(__name__)


class ConnectionStateManager:
    """
    Gestiona el estado de la conversación y coordina
    las transiciones de estado con soporte para interrupciones
    """
    
    def __init__(self):
        self.state = ConversationState.IDLE
        self.audio_buffer: List[bytes] = []
        self.lock = asyncio.Lock()
        
        # Task del TTS actual (para poder cancelarlo)
        self.tts_task: Optional[asyncio.Task] = None
        
        # Metadata
        self.session_start = datetime.utcnow()
        self.total_interruptions = 0
        self.total_turns = 0
        
        logger.info(f"Sesión iniciada: {self.state.value}")
    
    async def transition_to(self, new_state: ConversationState, reason: str = "") -> bool:
        """
        Transiciona a un nuevo estado de forma segura
        
        Args:
            new_state: Estado objetivo
            reason: Razón de la transición (para logging)
            
        Returns:
            True si la transición fue exitosa
        """
        async with self.lock:
            if not self.state.can_transition_to(new_state):
                logger.warning(
                    f"Transición inválida: {self.state.value} → {new_state.value}. "
                    f"Razón: {reason}"
                )
                return False
            
            old_state = self.state
            self.state = new_state
            
            logger.info(
                f"Estado: {old_state.value} → {new_state.value}"
                f"{f' ({reason})' if reason else ''}"
            )
            
            return True
    
    async def start_recording(self) -> bool:
        """Inicia la grabación de audio"""
        success = await self.transition_to(
            ConversationState.RECORDING,
            "voz detectada"
        )
        
        if success:
            self.audio_buffer.clear()
        
        return success
    
    async def add_audio_chunk(self, chunk: bytes):
        """Agrega un chunk al buffer de audio"""
        async with self.lock:
            if self.state == ConversationState.RECORDING:
                self.audio_buffer.append(chunk)
    
    async def get_recorded_audio(self) -> bytes:
        """Obtiene el audio grabado y limpia el buffer"""
        async with self.lock:
            audio = b''.join(self.audio_buffer)
            self.audio_buffer.clear()
            return audio
    
    async def handle_barge_in(self) -> bool:
        """
        Maneja la interrupción del usuario (barge-in)
        
        Returns:
            True si se interrumpió el TTS
        """
        async with self.lock:
            # Solo interrumpir si estamos hablando
            if self.state != ConversationState.SPEAKING:
                return False
            
            # Cancelar el TTS en curso
            if self.tts_task and not self.tts_task.done():
                logger.warning("⚠️ BARGE-IN: Usuario interrumpió el TTS")
                self.tts_task.cancel()
                
                try:
                    await self.tts_task
                except asyncio.CancelledError:
                    logger.debug("TTS task cancelada exitosamente")
                
                self.tts_task = None
                self.total_interruptions += 1
            
            # Transicionar a estado interrumpido
            await self.transition_to(
                ConversationState.INTERRUPTED,
                "usuario habló durante TTS"
            )
            
            return True
    
    def set_tts_task(self, task: asyncio.Task):
        """Registra la tarea de TTS actual"""
        self.tts_task = task
    
    def clear_tts_task(self):
        """Limpia la referencia a la tarea de TTS"""
        self.tts_task = None
    
    async def is_speaking(self) -> bool:
        """Verifica si el sistema está hablando"""
        async with self.lock:
            return self.state == ConversationState.SPEAKING
    
    async def is_recording(self) -> bool:
        """Verifica si el sistema está grabando"""
        async with self.lock:
            return self.state == ConversationState.RECORDING
    
    async def get_state(self) -> ConversationState:
        """Obtiene el estado actual"""
        async with self.lock:
            return self.state
    
    async def reset(self):
        """Reinicia el estado a IDLE"""
        async with self.lock:
            self.state = ConversationState.IDLE
            self.audio_buffer.clear()
            
            if self.tts_task and not self.tts_task.done():
                self.tts_task.cancel()
            
            self.tts_task = None
    
    def get_stats(self) -> dict:
        """Obtiene estadísticas de la sesión"""
        return {
            "current_state": self.state.value,
            "total_interruptions": self.total_interruptions,
            "total_turns": self.total_turns,
            "session_duration_seconds": (
                datetime.utcnow() - self.session_start
            ).total_seconds()
        }
