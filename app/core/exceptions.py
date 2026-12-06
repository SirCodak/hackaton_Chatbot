class QuotaExceededException(Exception):
    def __init__(self, Interacciones_Restantes: int = 0):
        self.Interacciones_Restantes = Interacciones_Restantes
        super().__init__(
            f"Monthly interaction quota exceeded. "
            f"Remaining: {Interacciones_Restantes}. Quota resets on the 1st of next month."
        )


class AgentInitializationError(Exception):
    """Raised when the SQL agent fails to initialize."""


class TenantNotFoundError(Exception):
    """Raised when a requested tenant_id is not registered."""
    def __init__(self, tenant_id: str):
        self.tenant_id = tenant_id
        super().__init__(f"Tenant '{tenant_id}' not found in tenant registry.")
