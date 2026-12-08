"""Answer a bare greeting with one fixed sentence, without calling the model.

The prompt asks for a one-sentence reply to "Hi", but Nova Lite keeps adding an
introduction and a question back. A greeting needs no model call at all.
"""

import re

_GREETING = re.compile(
    r"^\s*(hi|hello|hey|hiya|good (morning|afternoon|evening)|hola|buenas( tardes| noches| días)?|buenos días|qué tal|que tal)"
    r"(\s+(there|esteban|twin))?\s*[!¡.,?¿]*\s*$",
    re.IGNORECASE,
)

REPLY_EN = "Hi, I'm Esteban."
REPLY_ES = "¡Hola! Soy Esteban."


def greeting_reply(message: str) -> str | None:
    text = message or ""
    if not _GREETING.match(text):
        return None
    lowered = text.lower()
    spanish = any(w in lowered for w in ("hola", "buen", "qué tal", "que tal"))
    return REPLY_ES if spanish else REPLY_EN
