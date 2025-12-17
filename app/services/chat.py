"""
Integración con OpenAI Chat (streaming de tokens)
"""
import logging
from typing import AsyncGenerator, List, Dict
from openai import AsyncOpenAI

from app.config import get_settings

logger = logging.getLogger(__name__)
settings = get_settings()


class ChatService:
    """
    Cliente para conversación con OpenAI Chat (streaming)
    """
    
    def __init__(self):
        self.client = AsyncOpenAI(api_key=settings.openai_api_key)
        self.model = settings.openai_model
        
        # Historial de conversación (en memoria para este MVP)
        self.messages: List[Dict[str, str]] = [
            {
                "role": "system",
                "content": (
                    "Eres un asistente de voz amigable y conciso. "
                    "Responde de manera natural y conversacional, como si estuvieras hablando. "
                    "Mantén tus respuestas breves y al punto, ideales para ser escuchadas. "
                    "No uses markdown ni formato especial en tus respuestas."
                )
            }
        ]
        
        logger.info(f"ChatService inicializado con modelo: {self.model}")
    
    async def chat_stream(self, user_message: str) -> AsyncGenerator[str, None]:
        """
        Genera respuesta en streaming
        
        Args:
            user_message: Mensaje del usuario
            
        Yields:
            Tokens de la respuesta conforme se generan
        """
        if not user_message or not user_message.strip():
            logger.warning("Mensaje vacío, no se puede procesar")
            return
        
        try:
            # Agregar mensaje del usuario
            self.messages.append({
                "role": "user",
                "content": user_message
            })
            
            logger.info(f"💬 Usuario: {user_message}")
            
            # Generar respuesta en streaming
            response_chunks = []
            
            stream = await self.client.chat.completions.create(
                model=self.model,
                messages=self.messages,
                stream=True,
                temperature=0.7,
                max_tokens=500  # Limitar para respuestas concisas
            )
            
            async for chunk in stream:
                if chunk.choices[0].delta.content is not None:
                    token = chunk.choices[0].delta.content
                    response_chunks.append(token)
                    yield token
            
            # Guardar respuesta completa en historial
            full_response = "".join(response_chunks)
            self.messages.append({
                "role": "assistant",
                "content": full_response
            })
            
            logger.info(f"🤖 Asistente: {full_response}")
            
            # Limitar historial a últimos 10 mensajes (5 turnos)
            if len(self.messages) > 11:  # System + 10 mensajes
                self.messages = [self.messages[0]] + self.messages[-10:]
            
        except Exception as e:
            logger.error(f"Error en chat streaming: {e}", exc_info=True)
            yield "Lo siento, hubo un error procesando tu mensaje."
    
    def reset_conversation(self):
        """Reinicia la conversación"""
        system_message = self.messages[0]
        self.messages = [system_message]
        logger.info("Conversación reiniciada")
    
    def get_history(self) -> List[Dict[str, str]]:
        """Obtiene el historial de mensajes"""
        return self.messages.copy()
