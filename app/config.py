"""
Configuración del proyecto
"""
from pydantic_settings import BaseSettings
from functools import lru_cache


class Settings(BaseSettings):
    """Configuración general del proyecto"""
    
    # OpenAI
    openai_api_key: str
    openai_model: str = "gpt-4o-mini"
    whisper_model: str = "whisper-1"
    tts_model: str = "tts-1"
    tts_voice: str = "alloy"
    
    # Audio
    sample_rate: int = 16000
    channels: int = 1
    chunk_duration_ms: int = 32  # 512 samples @ 16kHz = 32ms
    
    # VAD (Voice Activity Detection)
    vad_threshold: float = 0.5
    vad_silence_duration_ms: int = 1200  # Aumentado para dar más tiempo antes de cortar
    min_speech_duration_ms: int = 500   # Aumentado para filtrar ruido breve
    
    # Sistema
    max_concurrent_connections: int = 100
    
    class Config:
        env_file = ".env"
        case_sensitive = False


@lru_cache()
def get_settings() -> Settings:
    """Obtener configuración (singleton)"""
    return Settings()
