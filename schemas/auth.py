# ============================================================
# SCHEMAS - AUTENTICAÇÃO E USUÁRIOS
# ============================================================
#
# Este módulo contém exclusivamente os contratos Pydantic
# utilizados pelas APIs de autenticação e gerenciamento
# de usuários.
#
# Não existe acesso ao banco de dados neste arquivo.
# Não existe regra de negócio neste arquivo.
# Não existe registro de endpoints FastAPI neste arquivo.
# ============================================================

from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from schemas.email_settings import clean_email


def _optional_email(value: str | None) -> str | None:
    return clean_email(value) if value and value.strip() else None


# ============================================================
# CRIAÇÃO DE USUÁRIO
# ============================================================

class UserCreate(BaseModel):
    """
    Dados necessários para criar um usuário no Control Room.

    role_id:
        Pode ser None quando o usuário for criado sem Role.
    """

    username: str
    # Vazia: o Lion gera a senha inicial. Integrações ainda podem informar.
    password: str | None = None
    name: str
    role_id: int | None = None
    email: str | None = Field(default=None, max_length=254)
    second_factor: Literal["totp", "email"] = "totp"

    _valid_email = field_validator("email")(_optional_email)


class InitialPasswordRequest(BaseModel):
    """email = enviar para a pessoa; show = mostrar ao administrador."""

    model_config = ConfigDict(extra="forbid")

    delivery: Literal["email", "show"]


class InitialPasswordMailed(BaseModel):
    model_config = ConfigDict(extra="forbid")

    delivery: Literal["email_sent", "email_failed"]
    email_hint: str
    expires_in_minutes: int


class InitialPasswordShown(BaseModel):
    """Única resposta que leva a senha, e uma vez só."""

    model_config = ConfigDict(extra="forbid")

    delivery: Literal["shown"]
    password: str
    expires_in_minutes: int


InitialPasswordResult = Annotated[
    InitialPasswordMailed | InitialPasswordShown, Field(discriminator="delivery")
]


class InitialPasswordResponse(BaseModel):
    status: Literal["success"]
    initial_password: InitialPasswordResult


class UserCreatedData(BaseModel):
    id: int
    username: str
    name: str
    is_active: int


class UserCreatedResponse(BaseModel):
    status: Literal["success"]
    message: str
    user: UserCreatedData
    # None quando a senha veio no pedido.
    initial_password: InitialPasswordResult | None


class UserCreateErrorResponse(BaseModel):
    status: Literal["error"]
    message: str


UserCreateResponse = Annotated[
    UserCreatedResponse | UserCreateErrorResponse, Field(discriminator="status")
]


class UserSignInUpdate(BaseModel):
    """E-mail e segundo passo do acesso de um usuário."""

    model_config = ConfigDict(extra="forbid")

    email: str | None = Field(max_length=254)
    second_factor: Literal["totp", "email"]

    _valid_email = field_validator("email")(_optional_email)


class UserSignInData(BaseModel):
    id: int
    email: str | None
    second_factor: Literal["totp", "email"]


class UserSignInResponse(BaseModel):
    status: Literal["success"]
    message: str
    user: UserSignInData


# ============================================================
# ALTERAÇÃO DO STATUS DO USUÁRIO
# ============================================================

class UserStatusUpdate(BaseModel):
    """
    Define se um usuário ficará ativo ou inativo.

    is_active:
        True  -> usuário ativo.
        False -> usuário inativo.
    """

    is_active: bool


# ============================================================
# ALTERAÇÃO DE SENHA
# ============================================================

class UserPasswordUpdate(BaseModel):
    """
    Dados necessários para alterar a senha de um usuário.

    new_password:
        Nova senha que será validada e posteriormente
        transformada em hash antes de ser armazenada.
    """

    new_password: str
# ============================================================
# ATUALIZAÇÃO DAS ROLES DE UM USUÁRIO
# ============================================================

class UserRolesUpdate(BaseModel):
    """
    Lista completa das Roles que o usuário deverá possuir.

    A lista recebida substitui as associações atuais.

    Exemplo:
        role_ids = [2, 3]

    Uma lista vazia remove todas as Roles:
        role_ids = []
    """

    role_ids: list[int]


# ============================================================
# LOGIN
# ============================================================

class UserLogin(BaseModel):
    """
    Credenciais utilizadas no login do Frontend e também
    na geração do Bearer Token da API.
    """

    username: str
    password: str


class InitialPasswordChange(BaseModel):
    new_password: str = Field(min_length=12, max_length=72)
    confirmation: str = Field(min_length=12, max_length=72)


class FirstAccessPasswordValidationError(BaseModel):
    detail: str


class MfaCodeVerification(BaseModel):
    code: str = Field(min_length=6, max_length=32)


class RecoveryCodesAcknowledgement(BaseModel):
    acknowledged: bool


class AuthFlowResponse(BaseModel):
    status: str
    message: str
    user: dict | None = None
    next_step: str | None = None
    secret: str | None = None
    provisioning_uri: str | None = None
    qr_svg: str | None = None
    recovery_codes: list[str] | None = None
    # Código por e-mail: para onde foi (mascarado) e os prazos em segundos.
    email_hint: str | None = None
    email_sent: bool | None = None
    resend_in: int | None = None
    code_expires_in: int | None = None


class SessionActivityResponse(BaseModel):
    """Resposta de POST /auth/activity.

    idle_timeout_seconds informa à tela depois de quanto tempo sem
    uso a sessão do navegador expira.
    """

    status: Literal["success"]
    idle_timeout_seconds: int
