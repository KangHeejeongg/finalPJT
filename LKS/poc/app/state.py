from dataclasses import dataclass, field
from typing import Optional


@dataclass
class AppState:
    retriever:  Optional[object] = None   # GlossRetriever
    translator: Optional[object] = None   # GlossTranslator (T5)
    word_db:    Optional[dict]   = None   # {gloss: clip_path}
    stt_model:  Optional[object] = None   # Whisper (lazy load)


state = AppState()
