"""Modelos do banco do SAVANNAZ Lion.

O antigo models.py foi dividido por domínio. Este pacote reexporta
todas as classes e `Base`, então `import models` e `from models import X`
continuam funcionando sem mudança.
"""

from database import Base

from models.agents import (  # noqa: F401
    Agent,
    AgentEnrollmentGrant,
)
from models.robots import (  # noqa: F401
    RobotFolder,
    Robot,
    RobotVersion,
)
from models.development import (  # noqa: F401
    DevelopmentFolder,
    DevelopmentStage,
    AutomationProject,
    ProjectStageHistory,
    ProjectCheckout,
    ProjectCheckoutHistory,
    DeveloperIdeSession,
    ProjectComment,
    ProjectCommentAttachment,
)
from models.templates import (  # noqa: F401
    AutomationTemplate,
    AutomationTemplateVersion,
    TemplateVersionLibraryDependency,
)
from models.libraries import (  # noqa: F401
    LibraryFolder,
    Library,
    LibraryVersion,
    ProjectLibraryDependency,
    ProjectLibraryDraft,
    LibraryCheckout,
    LibraryCheckoutHistory,
    RobotVersionLibraryDependency,
)
from models.executions import (  # noqa: F401
    Execution,
    Schedule,
)
from models.auth import (  # noqa: F401
    User,
    UserAuthChallenge,
    Role,
    UserRole,
    Permission,
    RolePermission,
    AuthRateLimit,
    UserSession,
)
from models.assistants import (  # noqa: F401
    BaboonAiProvider,
    BaboonAssistant,
    BaboonAssistantAuditEvent,
    BaboonAssistantFolder,
    BaboonAssistantRole,
    BaboonAssistantSettings,
    BaboonAssistantSource,
    BaboonAssistantDevice,
    BaboonAssistantRelease,
    BaboonConversation,
    BaboonMessage,
    BaboonMessageReference,
    BaboonSource,
    BaboonSourceVersion,
)
from models.mcp import (  # noqa: F401
    McpAuditEvent,
    McpSettings,
    McpToken,
    McpToolRole,
    McpToolSetting,
)
from models.variables import (  # noqa: F401
    GlobalVariable,
    GlobalVariableEvent,
)
from models.vault import (  # noqa: F401
    VaultFolder,
    VaultCredential,
    VaultField,
)

__all__ = [
    "Base",
    "Agent",
    "AgentEnrollmentGrant",
    "AuthRateLimit",
    "AutomationProject",
    "AutomationTemplate",
    "AutomationTemplateVersion",
    "BaboonAiProvider",
    "BaboonAssistant",
    "BaboonAssistantAuditEvent",
    "BaboonAssistantFolder",
    "BaboonAssistantRole",
    "BaboonAssistantSettings",
    "BaboonAssistantSource",
    "BaboonAssistantDevice",
    "BaboonAssistantRelease",
    "BaboonConversation",
    "BaboonMessage",
    "BaboonMessageReference",
    "BaboonSource",
    "BaboonSourceVersion",
    "DeveloperIdeSession",
    "DevelopmentFolder",
    "DevelopmentStage",
    "Execution",
    "GlobalVariable",
    "GlobalVariableEvent",
    "Library",
    "LibraryCheckout",
    "LibraryCheckoutHistory",
    "LibraryFolder",
    "LibraryVersion",
    "McpAuditEvent",
    "McpSettings",
    "McpToken",
    "McpToolRole",
    "McpToolSetting",
    "Permission",
    "ProjectCheckout",
    "ProjectCheckoutHistory",
    "ProjectComment",
    "ProjectCommentAttachment",
    "ProjectLibraryDependency",
    "ProjectLibraryDraft",
    "ProjectStageHistory",
    "Robot",
    "RobotFolder",
    "RobotVersion",
    "RobotVersionLibraryDependency",
    "Role",
    "RolePermission",
    "Schedule",
    "TemplateVersionLibraryDependency",
    "User",
    "UserAuthChallenge",
    "UserRole",
    "UserSession",
    "VaultCredential",
    "VaultField",
    "VaultFolder",
]
