"""
Modèles SQLAlchemy de l'application.

Importe l'ensemble des modèles afin qu'ils soient tous enregistrés
dans le registre de classes SQLAlchemy au démarrage de l'application.
"""

from app.models.user import User
from app.models.client import Client
from app.models.site import Site, SiteStatus
from app.models.google_account import GoogleAccount
from app.models.google_oauth_state import GoogleOAuthState
from app.models.hosting_account import HostingAccount, HostingProvider, HostingAccountStatus
from app.models.domain import Domain, DomainStatus
from app.models.metrics_snapshot import MetricsSnapshot
from app.models.page_metrics import PageMetrics
from app.models.system_setting import SystemSetting

__all__ = [
    "User",
    "Client",
    "Site",
    "SiteStatus",
    "GoogleAccount",
    "GoogleOAuthState",
    "HostingAccount",
    "HostingProvider",
    "HostingAccountStatus",
    "Domain",
    "DomainStatus",
    "MetricsSnapshot",
    "PageMetrics",
    "SystemSetting",
]
