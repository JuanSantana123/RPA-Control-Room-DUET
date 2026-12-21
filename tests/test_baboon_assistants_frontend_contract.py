"""Contrato entre os modelos Pydantic dos Assistentes e o frontend.

- frontend/src/types/baboonAssistants.ts precisa ter os mesmos campos
  dos modelos em schemas/baboon_assistants.py (inclusive os herdados
  por `extends`);
- cada endereço usado em frontend/src/services/baboonAssistantsApi.ts
  precisa existir no router /baboon/assistants com o mesmo método.
"""

import re
import typing
from pathlib import Path

import pytest

from api.baboon_assistants import router
from schemas import baboon_assistants as schemas

ROOT = Path(__file__).resolve().parents[1]
TYPES_FILE = ROOT / "frontend" / "src" / "types" / "baboonAssistants.ts"
SERVICE_FILE = ROOT / "frontend" / "src" / "services" / "baboonAssistantsApi.ts"

MODELS = [
    "AIPriceSave",
    "AIPriceItem",
    "AIBudgetSave",
    "AIBudgetItem",
    "AIBudgetTarget",
    "AIBudgetTargets",
    "AIUsageTokens",
    "AIUsageCost",
    "AIUsageTotals",
    "AIUsageInputParts",
    "AIUsageCall",
    "AIRunUsage",
    "AIUsageGroup",
    "AIUsageSummary",
    "ProviderSave",
    "ProviderItem",
    "ProviderModelOption",
    "ProviderTemplatePreset",
    "VectorStoreOption",
    "VectorStoreSave",
    "VectorStoreItem",
    "VectorStoreTemplatePreset",
    "EmbeddingProviderOption",
    "KnowledgeSemanticOptions",
    "ActionResult",
    "SourceSave",
    "SourceToolItem",
    "SourceVersionItem",
    "SourceItem",
    "SourceTestRequest",
    "SourceTestExcerpt",
    "SourceTestResult",
    "VaultCredentialOption",
    "GlobalVariableOption",
    "ContentFilterCompany",
    "ContentFilterAgent",
    "AssistantSave",
    "AssistantPublish",
    "AssistantDeviceAdd",
    "AssistantDeviceStatus",
    "AssistantDevicesStatus",
    "AssistantAdminItem",
    "AssistantStats",
    "AssistantReleaseItem",
    "AssistantSettings",
    "AssistantSettingsSave",
    "PdfReaderPackageItem",
    "PdfReaderPackageTest",
    "FolderSave",
    "FolderItem",
    "RoleOption",
    "UserOption",
    "AiDeviceOption",
    "AdminCapabilities",
    "UiFlags",
    "NewScreensSave",
    "FavoriteSave",
    "AssistantPublicItem",
    "ConversationSummary",
    "ConversationRename",
    "AuditAssistantOption",
    "MessageFile",
    "MessageItem",
    "MessageAttachment",
    "ConversationDetail",
    "AskRequest",
    "AskResult",
    "PendingAction",
    "DecisionRequest",
    "AssistantAuditItem",
    "AssistantAuditPage",
    "KnowledgeRole",
    "KnowledgeBaseSave",
    "KnowledgeBaseItem",
    "KnowledgeSiteAdd",
    "KnowledgeDocumentItem",
    "ChatAttachmentItem",
    "AttachmentIncorporate",
    "AffectedAgent",
    "AssistantRunItem",
    "AssistantRunStep",
    "SourceErrorItem",
    "SourceErrorDetail",
    "AssistantRunDetail",
    "AssistantRunPage",
    "AssistantRunCancel",
    "DeviceOccupancyItem",
    "McpToolLink",
    "McpServerSave",
    "McpToolItem",
    "McpAgentRef",
    "McpServerOption",
    "McpServerItem",
    "McpTestRequest",
    "McpTestResult",
    "McpDiscoverRequest",
    "McpDiscoverResult",
    "McpConnection",
    "McpConnectRequest",
    "McpConnectStart",
    "McpOauthComplete",
    "McpOauthCompleteResult",
]

INTERFACE_RE = re.compile(
    r"export interface (\w+)(?:\s+extends\s+(\w+))?\s*\{(.*?)\n\}",
    re.DOTALL,
)
FIELD_RE = re.compile(r"^\s*(\w+)\??\s*:", re.MULTILINE)
CALL_RE = re.compile(r"api\.(get|post|put|delete)<?[^(]*\(\s*`\$\{BASE\}([^`]*)`")


def _interfaces() -> dict[str, set[str]]:
    source = TYPES_FILE.read_text(encoding="utf-8")
    raw: dict[str, tuple[str | None, set[str]]] = {}
    for name, parent, body in INTERFACE_RE.findall(source):
        raw[name] = (parent or None, set(FIELD_RE.findall(body)))

    def resolve(name: str) -> set[str]:
        parent, fields = raw[name]
        return fields | (resolve(parent) if parent else set())

    return {name: resolve(name) for name in raw}


@pytest.mark.parametrize("model_name", MODELS)
def test_frontend_interface_matches_pydantic_model(model_name):
    interfaces = _interfaces()
    assert model_name in interfaces, f"interface {model_name} ausente em types/baboonAssistants.ts"
    model = getattr(schemas, model_name)
    assert interfaces[model_name] == set(model.model_fields)


def test_frontend_literals_match_backend():
    source = TYPES_FILE.read_text(encoding="utf-8")
    kind = re.search(r"export type ProviderKind\s*=\s*([^;]+);", source)
    assert kind, "ProviderKind ausente"
    annotation = schemas.ProviderItem.model_fields["kind"].annotation
    assert set(re.findall(r'"([^"]+)"', kind.group(1))) == set(typing.get_args(annotation))

    role = re.search(r"\brole:\s*([^;]+);", source)
    assert role, "MessageItem.role ausente"
    annotation = schemas.MessageItem.model_fields["role"].annotation
    assert set(re.findall(r'"([^"]+)"', role.group(1))) == set(typing.get_args(annotation))

    workload = re.search(r"workload_role:\s*([^;]+);", source)
    assert workload, "AiDeviceOption.workload_role ausente"
    annotation = schemas.AiDeviceOption.model_fields["workload_role"].annotation
    assert set(re.findall(r'"([^"]+)"', workload.group(1))) == set(typing.get_args(annotation))


def _backend_routes() -> set[tuple[str, str]]:
    routes = set()
    for route in router.routes:
        path = re.sub(r"\{[^}]+\}", "{}", route.path)
        for method in route.methods:
            routes.add((method.lower(), path))
    return routes


def test_frontend_service_paths_exist_in_backend():
    source = SERVICE_FILE.read_text(encoding="utf-8")
    calls = CALL_RE.findall(source)
    assert len(calls) >= 25, "o teste deixou de encontrar as chamadas do serviço"
    backend = _backend_routes()
    for method, suffix in calls:
        path = re.sub(r"\$\{[^}]+\}", "{}", f"/baboon/assistants{suffix}")
        assert (method, path) in backend, f"{method.upper()} {path} não existe no backend"



FORMAT_FILE = ROOT / "frontend" / "src" / "components" / "baboon" / "assistants" / "assistantFormat.ts"
_EVENTO_RE = re.compile(
    r'(?:evento|event)\s*=\s*"((?:chat|conversation|assistant|source|folder|provider|settings|audit|knowledge|mcp)\.[a-z_.]+)"'
)


def _eventos_do_backend() -> set[str]:
    eventos: set[str] = set()
    for arquivo in list((ROOT / "baboon").glob("*.py")) + [ROOT / "api" / "baboon_assistants.py"]:
        eventos.update(_EVENTO_RE.findall(arquivo.read_text(encoding="utf-8")))
    return eventos


def test_every_backend_audit_event_has_a_frontend_label():
    texto = FORMAT_FILE.read_text(encoding="utf-8")
    bloco = re.search(r"ASSISTANT_AUDIT_EVENT_LABELS[^{]*\{(.*?)\n\};", texto, re.S)
    assert bloco, "o mapa de rótulos da auditoria não foi encontrado"
    rotulos = set(re.findall(r'^\s*(?:get )?"([^"]+)"(?:\(\))?[ :]', bloco.group(1), re.M))
    eventos = _eventos_do_backend()
    assert len(eventos) >= 40, "o teste deixou de encontrar os eventos do backend"
    faltando = sorted(eventos - rotulos)
    assert not faltando, f"eventos sem rótulo na auditoria: {faltando}"


def test_every_backend_audit_outcome_is_a_known_literal():
    validos = set(typing.get_args(schemas.AuditOutcome))
    achados: set[str] = set()
    for arquivo in list((ROOT / "baboon").glob("*.py")) + [ROOT / "api" / "baboon_assistants.py"]:
        achados.update(re.findall(r'outcome\s*=\s*"([a-z_]+)"', arquivo.read_text(encoding="utf-8")))
    assert achados, "o teste deixou de encontrar os resultados gravados"
    assert achados <= validos, f"resultados fora do contrato: {sorted(achados - validos)}"
