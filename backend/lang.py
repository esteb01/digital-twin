"""Tell Spanish from English with common words. Shared by the server and the eval.

Capitalized words are skipped for accents, so Spanish proper nouns
(Universidad de las Américas) don't flip an English text.
"""

import re

_SPANISH_HINTS = {
    "el", "la", "los", "las", "de", "que", "y", "en", "un", "una", "es", "mi", "por",
    "con", "para", "no", "sí", "estoy", "soy", "tengo", "como", "del", "al", "lo", "más",
    "qué", "cuál", "cómo", "dónde", "estás", "eres", "tu", "tus", "hola",
}
_ENGLISH_HINTS = {
    "the", "and", "is", "i", "my", "of", "to", "in", "a", "for", "with", "not", "am",
    "have", "it", "on", "as", "at", "this", "you", "your", "are", "what", "how", "hi",
}


def detect_language(text: str) -> str:
    tokens = re.findall(r"[A-Za-záéíóúñüÁÉÍÓÚÑÜ]+", text or "")
    lowered = [t.lower() for t in tokens]
    es = sum(word in _SPANISH_HINTS for word in lowered)
    es += sum(1 for t in tokens if t[0].islower() and re.search(r"[áéíóúñ]", t))
    es += len(re.findall(r"[¿¡]", text or ""))
    en = sum(word in _ENGLISH_HINTS for word in lowered)
    return "es" if es > en else "en"


def language_instruction(message: str) -> str:
    if detect_language(message) == "es":
        return "The visitor wrote in Spanish. Write your whole answer in Spanish, but keep names and official titles (such as the thesis title) exactly as in your sources."
    return "The visitor wrote in English. Write your whole answer in English."
