"""Every table. Importing this package registers them all on SQLModel.metadata."""

from database.schema.assistants import Assistant, AssistantVersion, AssistantVersionDocument
from database.schema.billing import (
    AssistantCredit,
    CreditAccount,
    CreditPurchase,
    CreditReservation,
    CreditTransfer,
    RateLimit,
)
from database.schema.catalogue import AiModel
from database.schema.documents import Chunk, Document, DocumentVersion
from database.schema.evals import (
    EvalAdvice,
    EvalCase,
    EvalCaseSource,
    EvalRerun,
    EvalResult,
    EvalRun,
)
from database.schema.mail import EmailMessage
from database.schema.tenants import (
    AssistantMember,
    Invitation,
    InvitationAssistant,
    Membership,
    Tenant,
)
from database.schema.widget import (
    AllowedOrigin,
    Conversation,
    Message,
    MessageCitation,
    PublishableKey,
    Ticket,
    WidgetSession,
)

__all__ = [
    "AiModel",
    "AllowedOrigin",
    "Assistant",
    "AssistantCredit",
    "AssistantMember",
    "AssistantVersion",
    "AssistantVersionDocument",
    "Chunk",
    "Conversation",
    "CreditAccount",
    "CreditPurchase",
    "CreditReservation",
    "CreditTransfer",
    "Document",
    "DocumentVersion",
    "EmailMessage",
    "EvalAdvice",
    "EvalCase",
    "EvalCaseSource",
    "EvalRerun",
    "EvalResult",
    "EvalRun",
    "Invitation",
    "InvitationAssistant",
    "Membership",
    "Message",
    "MessageCitation",
    "PublishableKey",
    "RateLimit",
    "Tenant",
    "Ticket",
    "WidgetSession",
]
