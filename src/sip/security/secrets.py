"""Secrets Management — Phase 10 §10.10.

Abstracts sensitive credentials from application logic. Never logs or exposes secrets.
"""

from typing import Protocol, Optional
import os

from sip.core.logging import get_logger

logger = get_logger(__name__)

class SecretManager(Protocol):
    """Protocol for safely retrieving secrets (API keys, DB credentials)."""
    
    def get_secret(self, key: str) -> Optional[str]:
        """Retrieve a secret by its key name."""
        ...

class EnvSecretManager:
    """Environment-based secret manager.
    
    In production, this could be replaced with AWS Secrets Manager or HashiCorp Vault.
    """
    
    def get_secret(self, key: str) -> Optional[str]:
        # Secrets are never logged here
        return os.environ.get(key)

_manager: SecretManager = EnvSecretManager()

def get_secret_manager() -> SecretManager:
    return _manager
