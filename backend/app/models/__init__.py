"""Export all ORM models so SQLAlchemy registers every table on Base.metadata."""

from app.models.automation import AutomationJob, AutomationSettings
from app.models.email_account import ConnectedEmailAccount
from app.models.email_draft import EmailDraft
from app.models.founder import Founder, FounderNote, FounderShortlist, FounderSource
from app.models.founder_contact import ContactVerificationRecord, FounderContact
from app.models.match import Match
from app.models.outreach import OutreachEvent
from app.models.profile import Profile
from app.models.startup import Startup
from app.models.user import User

__all__ = [
    "User",
    "Profile",
    "Startup",
    "Founder",
    "FounderSource",
    "FounderShortlist",
    "FounderNote",
    "FounderContact",
    "ContactVerificationRecord",
    "ConnectedEmailAccount",
    "AutomationSettings",
    "AutomationJob",
    "Match",
    "EmailDraft",
    "OutreachEvent",
]
