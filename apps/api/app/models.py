"""Importa tutti i modelli: serve ad Alembic per vedere l'intero schema."""
from app.auth.models import User, UserSession  # noqa: F401
from app.character.models import Character, CharacterVersion  # noqa: F401
from app.conversation.models import Conversation, Message  # noqa: F401
from app.memory.models import Memory, MemoryRun  # noqa: F401
from app.notifications.models import PushSubscription, ServerKey, SpontaneousSettings  # noqa: F401
