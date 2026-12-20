# ============================================================
# API - AUTENTICAÇÃO
# ============================================================
#
# Responsabilidade deste módulo:
#
#     - registrar os endpoints HTTP de autenticação;
#     - declarar as permissões RBAC necessárias;
#     - receber parâmetros HTTP;
#     - abrir/fechar sessões do banco;
#     - delegar regras de negócio aos services.
#
# As regras de negócio foram separadas em:
#
#     auth/users_service.py
#     auth/user_roles_service.py
#     auth/authentication_service.py
#
# Os contratos Pydantic ficam em:
#
#     schemas/auth.py
#
# ============================================================
from fastapi import (
    APIRouter,
    Request,
    Response,
    Cookie,
    Depends,
    HTTPException,
)
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.routing import APIRoute

from database import SessionLocal

from auth.dependencies import (
    get_usuario_atual,
    bearer_scheme,
    erro_sessao_navegador,
)
from auth.origin_security import validar_origin_cookie
from auth.session import registrar_atividade_sessao
from auth.session_credentials import SESSAO_INATIVIDADE_MAXIMA
# Dependency responsável pela autorização RBAC das rotas.
from auth.permissions import require_permission

# Consulta a política de segurança utilizada pelo cookie
# de autenticação do Frontend.
from auth.security import cookie_secure_habilitado

from schemas.auth import (
    InitialPasswordRequest,
    InitialPasswordResponse,
    UserCreate,
    UserCreateResponse,
    UserStatusUpdate,
    UserPasswordUpdate,
    UserRolesUpdate,
    UserLogin,
    InitialPasswordChange,
    FirstAccessPasswordValidationError,
    UserSignInResponse,
    UserSignInUpdate,
    MfaCodeVerification,
    RecoveryCodesAcknowledgement,
    AuthFlowResponse,
    SessionActivityResponse,
)

from auth.initial_password_service import reissue_initial_password
from auth.users_service import (
    alterar_forma_de_acesso_service,
    alterar_status_usuario_service,
    criar_usuario_service,
    alterar_senha_usuario_service,
    listar_usuarios_service,
    excluir_usuario_service,
)

# ============================================================
# USER ROLES
# ============================================================
#
# A relação User -> Role possui um único domínio de negócio.
# O router /auth apenas preserva seu contrato HTTP histórico.
# ============================================================

from user_roles.service import (
    substituir_roles_usuario_service,
)

from auth.authentication_service import (
    gerar_token_api_service,
    fazer_login_service,
    usuario_atual_service,
    fazer_logout_service,
)
from auth.authentication_audit import registrar_desafio_recusado
from auth.email_code_service import resend_email_code, verify_email_code
from auth.preauth_service import ChallengeError
from auth.mfa_security import IdentitySecurityError
from auth.secure_access_service import (
    SecureAccessError,
    acknowledge_recovery_codes,
    begin_mfa_enrollment,
    change_initial_password,
    confirm_mfa_enrollment,
    verify_second_factor,
)


PREAUTH_COOKIE = "savannaz_auth_challenge"


def _set_preauth_cookie(response: Response, value: str, max_age: int = 600) -> None:
    response.set_cookie(
        key=PREAUTH_COOKIE,
        value=value,
        max_age=max_age,
        httponly=True,
        samesite="lax",
        secure=cookie_secure_habilitado(),
    )


def _preauth_max_age(estado: dict) -> int:
    """O cookie dura o código por e-mail mais dez minutos para pedir outro."""

    return 600 + int(estado.get("code_expires_in") or 0)


def _set_session_cookie(response: Response, value: str) -> None:
    response.set_cookie(
        key="session_id",
        value=value,
        httponly=True,
        samesite="lax",
        secure=cookie_secure_habilitado(),
    )


def _challenge_error(error: Exception) -> HTTPException:
    # Apenas desafios inválidos/expirados são registrados aqui; códigos
    # recusados já geram um evento com o usuário e o contador.
    if isinstance(error, ChallengeError):
        registrar_desafio_recusado(motivo=str(error))
    return HTTPException(status_code=401, detail=str(error))


class _FirstAccessPasswordRoute(APIRoute):
    def get_route_handler(self):
        handle = super().get_route_handler()

        async def handle_without_password_echo(request: Request) -> Response:
            try:
                return await handle(request)
            except RequestValidationError as error:
                error_types = {issue["type"] for issue in error.errors()}
                if "string_too_short" in error_types:
                    message = "A senha deve possuir pelo menos 12 caracteres."
                elif "string_too_long" in error_types:
                    message = "A senha deve possuir no máximo 72 bytes."
                else:
                    message = "Preencha a nova senha e a confirmação."
                return JSONResponse(status_code=422, content={"detail": message})

        return handle_without_password_echo


# ============================================================
# ROUTER
# ============================================================

router = APIRouter(
    prefix="/auth",
    tags=["Autenticação"],
)


# ============================================================
# CONEXÃO COM O BANCO
# ============================================================

def get_db():
    """
    Cria uma sessão SQLAlchemy para a requisição atual.

    O fechamento ocorre automaticamente quando a dependency
    termina, inclusive em caso de erro.
    """

    db = SessionLocal()

    try:
        yield db

    finally:
        db.close()


# ============================================================
# CADASTRAR USUÁRIO
# ============================================================

@router.post(
    "/users",
    response_model=UserCreateResponse,
    summary="Criar usuário",
    description=(
        "Cria um novo usuário no Control Room. "
        "O usuário pode ser associado a uma Role durante o cadastro. "
        "O username deve ser único. "
        "Requer a permissão 'Users:create'."
    ),
)
def criar_usuario(
    request: UserCreate,
    response: Response,
    usuario=Depends(
        require_permission(
            "Users",
            "create",
        )
    ),
):
    """
    Cria um usuário e opcionalmente associa uma Role.
    """

    db = SessionLocal()

    try:
        response.headers["Cache-Control"] = "no-store"
        return criar_usuario_service(
            request=request,
            db=db,
            usuario_executor=usuario,
        )

    finally:
        db.close()


# ============================================================
# ALTERAR SENHA DE USUÁRIO
# ============================================================

@router.put(
    "/users/{user_id}/password",
    summary="Alterar senha de usuário",
    description=(
        "Altera a senha de um usuário específico. "
        "A nova senha é transformada em hash antes de ser armazenada. "
        "Requer a permissão 'Users:edit'."
    ),
)
def alterar_senha_usuario(
    user_id: int,
    request: UserPasswordUpdate,
    usuario=Depends(
        require_permission(
            "Users",
            "edit",
        )
    ),
):
    
    """
        Altera a senha de um usuário.

        A nova senha é recebida através de new_password,
        transformada em hash pelo service e, após a alteração,
        as credenciais existentes do usuário são revogadas.
    """

    db = SessionLocal()

    try:
        return alterar_senha_usuario_service(
            user_id=user_id,
            request=request,
            db=db,

            # Usuário autenticado responsável pela alteração.
            usuario_executor=usuario,
        )

    finally:
        db.close()


# ============================================================
# LISTAR USUÁRIOS
# ============================================================

@router.get(
    "/users",
    summary="Listar usuários",
    description=(
        "Retorna todos os usuários cadastrados no Control Room, "
        "incluindo as Roles associadas a cada usuário. "
        "Senhas e password_hash nunca são retornados. "
        "Não é necessário informar parâmetros. "
        "Requer a permissão 'Users:view'."
    ),
)
def listar_usuarios(
    usuario=Depends(
        require_permission(
            "Users",
            "view",
        )
    ),
):
    """
    Lista os usuários e suas respectivas Roles.
    """

    db = SessionLocal()

    try:
        return listar_usuarios_service(
            db=db,
        )

    finally:
        db.close()


# ============================================================
# ALTERAR STATUS DO USUÁRIO
# ============================================================
#
# Segunda ocorrência existente no arquivo original.
#
# Não remover ainda.
# ============================================================

@router.patch(
    "/users/{user_id}/status",
    summary="Ativar ou desativar usuário",
    description=(
        "Altera o status de ativação de um usuário. "
        "Usuários desativados não conseguem realizar login. "
        "Requer a permissão 'Users:edit'."
    ),
)
def alterar_status_usuario(
    user_id: int,
    request: UserStatusUpdate,
    usuario=Depends(
        require_permission(
            "Users",
            "edit",
        )
    ),
):
    """
    Ativa ou desativa um usuário do Control Room.

    Ao desativar, as sessões e os tokens existentes do
    usuário também são revogados pelo service.
    """

    db = SessionLocal()

    try:
        return alterar_status_usuario_service(
            user_id=user_id,
            request=request,
            db=db,

            # Usuário autenticado que está executando
            # a operação administrativa.
            usuario_executor=usuario,
        )

    finally:
        db.close()


# ============================================================
# SENHA INICIAL
# ============================================================

@router.post(
    "/users/{user_id}/initial-password",
    response_model=InitialPasswordResponse,
    summary="Enviar ou mostrar outra senha inicial",
)
def emitir_senha_inicial(
    user_id: int,
    request: InitialPasswordRequest,
    response: Response,
    usuario=Depends(require_permission("Users", "edit")),
):
    db = SessionLocal()
    try:
        response.headers["Cache-Control"] = "no-store"
        return reissue_initial_password(db, user_id, request, usuario)
    finally:
        db.close()


# ============================================================
# FORMA DE ACESSO (E-MAIL E SEGUNDO PASSO)
# ============================================================

@router.patch(
    "/users/{user_id}/sign-in",
    response_model=UserSignInResponse,
    summary="Alterar e-mail e segundo passo do acesso",
)
def alterar_forma_de_acesso(
    user_id: int,
    request: UserSignInUpdate,
    usuario=Depends(require_permission("Users", "edit")),
):
    db = SessionLocal()
    try:
        return alterar_forma_de_acesso_service(user_id, request, db, usuario)
    finally:
        db.close()


# ============================================================
# CONSULTAR ROLES DE UM USUÁRIO
# ============================================================

@router.get(
    "/users/{user_id}/roles",
    summary="Listar Roles do usuário",
    description=(
        "Retorna todas as Roles associadas a um usuário específico. "
        "É necessário informar o ID do usuário. "
        "Requer a permissão 'Users:view'."
    ),
)
def listar_roles_usuario(
    user_id: int,
    usuario=Depends(
        require_permission(
            "Users",
            "view",
        )
    ),
):
    """
    Lista as Roles associadas ao usuário informado.
    """

    db = SessionLocal()

    try:
        return listar_roles_usuario_service(
            user_id=user_id,
            db=db,
        )

    finally:
        db.close()


# ============================================================
# ATUALIZAR ROLES DO USUÁRIO
# ============================================================

@router.put(
    "/users/{user_id}/roles",
    summary="Atualizar Roles do usuário",
    description=(
        "Substitui as Roles atuais de um usuário pela lista "
        "de Roles informada. "
        "É possível adicionar, trocar ou remover Roles. "
        "Para remover todas as Roles, envie 'role_ids' como []. "
        "Requer a permissão 'Users:edit'."
    ),
)
def atualizar_roles_usuario(
    user_id: int,
    request: UserRolesUpdate,
    usuario=Depends(
        require_permission(
            "Users",
            "edit",
        )
    ),
):
    """
    Substitui as Roles atuais do usuário.
    """

    db = SessionLocal()

    try:
        return substituir_roles_usuario_service(
            user_id=user_id,
            request=request,
            db=db,

            # Identidade do usuário responsável pela alteração.
            # O domínio User Roles utiliza essa identidade para
            # impedir delegação de privilégios superiores.
            usuario_executor=usuario,
        )

    finally:
        db.close()


# ============================================================
# EXCLUIR USUÁRIO
# ============================================================

@router.delete(
    "/users/{user_id}",
    summary="Excluir usuário",
    description=(
        "Exclui um usuário do Control Room. "
        "As associações do usuário com suas Roles também são removidas. "
        "É necessário informar o ID do usuário. "
        "Requer a permissão 'Users:delete'."
    ),
)
def excluir_usuario(
    user_id: int,
    usuario=Depends(
        require_permission(
            "Users",
            "delete",
        )
    ),
):
    """
    Exclui o usuário e suas associações UserRole.
    """

    db = SessionLocal()

    try:
        return excluir_usuario_service(
            user_id=user_id,
            db=db,

            # Usuário autenticado responsável pela operação.
            usuario_executor=usuario,
        )

    finally:
        db.close()


# ============================================================
# GERAR TOKEN DA API
# ============================================================

@router.post(
    "/token",
    summary="Gerar Token API",
    description=(
        "Gera um access_token para autenticação da API "
        "por meio de Bearer Token. "
        "Utilize username e password de um usuário válido. "
        "O token gerado é utilizado para chamadas da API/Swagger "
        "que exigem autenticação Bearer. "
        "Este endpoint não cria uma sessão de navegador "
        "nem utiliza o cookie session_id."
    ),
)
def gerar_token_api(
    request: UserLogin,
    http_request: Request,
):
    """
    Gera um Bearer Token para utilização da API.
    """

    db = SessionLocal()

    try:
        # O IP utilizado pelo rate limit é o endereço da
        # conexão observado pelo servidor.
        #
        # Não confiamos diretamente em X-Forwarded-For.
        ip_origem = (
            http_request.client.host
            if http_request.client
            else None
        )

        return gerar_token_api_service(
            request=request,
            db=db,
            ip_origem=ip_origem,
        )

    finally:
        db.close()


# ============================================================
# LOGIN
# ============================================================

@router.post(
    "/login",
    summary="Fazer login",
    description=(
        "Autentica um usuário no Control Room e cria uma sessão "
        "para utilização pelo Frontend. "
        "Em caso de sucesso, o Control Room cria uma sessão "
        "e envia o cookie 'session_id' ao navegador."
    ),
    response_model=AuthFlowResponse,
)
def fazer_login(
    request: UserLogin,
    response: Response,
    http_request: Request,
):
    """
    Realiza o login do Frontend.

    O service cria a sessão no banco.
    O router grava o session_id no cookie HttpOnly.
    """

    db = SessionLocal()

    try:

        # O endereço utilizado pelo rate limit vem da conexão
        # observada pelo servidor.
        #
        # Não utilizamos X-Forwarded-For diretamente porque
        # esse header somente deve ser confiado quando a
        # infraestrutura de proxy estiver explicitamente
        # configurada como confiável.
        ip_origem = (
            http_request.client.host
            if http_request.client
            else None
        )

        resultado = fazer_login_service(
            request=request,
            db=db,
            ip_origem=ip_origem,
        )

        # ----------------------------------------------------
        # LOGIN RECUSADO
        # ----------------------------------------------------
        #
        # O comportamento HTTP/JSON original é preservado.
        # Se não houve sucesso, simplesmente devolvemos o
        # resultado produzido pelo service.
        # ----------------------------------------------------

        if resultado.get("status") == "error":
            return resultado

        if resultado.get("status") != "success":
            challenge_token = resultado.pop("challenge_token")
            _set_preauth_cookie(response, challenge_token, _preauth_max_age(resultado))
            return {
                **resultado,
                "next_step": resultado["status"],
            }

        # O session_id é informação interna necessária apenas
        # para criar o cookie.
        session_id = resultado.pop(
            "session_id"
        )

        # ----------------------------------------------------
        # ----------------------------------------------------
        # COOKIE DE AUTENTICAÇÃO
        # ----------------------------------------------------
        #
        # O cookie permanece HttpOnly para impedir acesso por
        # JavaScript executado no navegador.
        #
        # SameSite=Lax reduz o envio do cookie em requisições
        # cross-site.
        #
        # A flag Secure é controlada pelo ambiente:
        #
        #     CONTROL_ROOM_COOKIE_SECURE=false
        #         Desenvolvimento local via HTTP.
        #
        #     CONTROL_ROOM_COOKIE_SECURE=true
        #         Produção utilizando HTTPS.
        #
        # Dessa forma não quebramos o desenvolvimento local e
        # não precisamos alterar código para ativar a proteção
        # em produção.
        # ----------------------------------------------------

        _set_session_cookie(response, session_id)

        return resultado

    finally:
        db.close()


# ============================================================
# USUÁRIO ATUAL
# ============================================================

@router.get(
    "/me",
    summary="Obter usuário atual",
    description=(
        "Retorna os dados do usuário atualmente autenticado. "
        "Além dos dados básicos, retorna as permissões efetivas "
        "obtidas através das Roles do usuário."
    ),
)
def usuario_atual(
    usuario=Depends(
        get_usuario_atual
    ),
):
    """
    Retorna o usuário autenticado e suas permissões efetivas.
    """

    db = SessionLocal()

    try:
        return usuario_atual_service(
            usuario=usuario,
            db=db,
        )

    finally:
        db.close()


# ============================================================
# LOGOUT
# ============================================================

@router.post(
    "/logout",
    summary="Fazer logout",
    description=(
        "Encerra a autenticação atual do usuário. "
        "Pode ser utilizado pelo Frontend através do cookie "
        "'session_id' ou pela API/Swagger através de "
        "Authorization: Bearer <access_token>. "
        "A credencial correspondente é revogada no Control Room."
    ),
)
def fazer_logout(
    response: Response,

    # Cookie utilizado pela autenticação do Frontend.
    session_id: str | None = Cookie(
        default=None
    ),

    # Bearer opcional utilizado por Swagger/clientes da API.
    credentials=Depends(
        bearer_scheme
    ),

    # A requisição somente prossegue quando existe uma
    # autenticação válida.
    usuario=Depends(
        get_usuario_atual
    ),
):
    """
    Revoga a credencial utilizada e remove o cookie
    session_id do navegador.
    """

    db = SessionLocal()

    try:

        # ----------------------------------------------------
        # EXTRAIR BEARER TOKEN
        # ----------------------------------------------------

        access_token = None

        if credentials:
            access_token = (
                credentials.credentials
            )

        resultado = fazer_logout_service(
            usuario=usuario,
            db=db,
            session_id=session_id,
            access_token=access_token,
        )

        # A remoção do cookie é responsabilidade da camada
        # HTTP e permanece no router.
        response.delete_cookie(
            key="session_id"
        )

        return resultado

    finally:
        db.close()


# ============================================================
# ATIVIDADE DA SESSÃO DO NAVEGADOR
# ============================================================

@router.post(
    "/activity",
    response_model=SessionActivityResponse,
    summary="Registrar uso da sessão do navegador",
    description=(
        "Registra uma ação real da pessoa (clique, tecla ou "
        "navegação) e mantém a sessão do navegador aberta. "
        "A sessão expira depois de 30 minutos sem esta chamada. "
        "Aceita somente o cookie 'session_id'; tokens da API "
        "expiram apenas por tempo total."
    ),
)
def registrar_atividade(
    request: Request,
    session_id: str | None = Cookie(
        default=None
    ),
):
    """
    Renova o prazo de inatividade da sessão do navegador.

    As atualizações automáticas das telas não chamam esta rota,
    então não mantêm aberta uma sessão abandonada.
    """

    validar_origin_cookie(
        request=request,
    )

    resultado = registrar_atividade_sessao(
        session_id
    )

    if not resultado.usuario:
        raise erro_sessao_navegador(resultado.motivo)

    return SessionActivityResponse(
        status="success",
        idle_timeout_seconds=int(
            SESSAO_INATIVIDADE_MAXIMA.total_seconds()
        ),
    )


_first_access_password_router = APIRouter(route_class=_FirstAccessPasswordRoute)


@_first_access_password_router.post(
    "/first-access/password",
    response_model=AuthFlowResponse,
    responses={422: {"model": FirstAccessPasswordValidationError}},
)
def trocar_senha_inicial(
    request: InitialPasswordChange,
    response: Response,
    challenge_token: str | None = Cookie(default=None, alias=PREAUTH_COOKIE),
):
    if not challenge_token:
        raise HTTPException(status_code=401, detail="O acesso inicial expirou.")
    db = SessionLocal()
    try:
        phase, session_id = change_initial_password(
            db,
            challenge_token,
            request.new_password,
            request.confirmation,
        )
        if session_id:
            _set_session_cookie(response, session_id)
            response.delete_cookie(PREAUTH_COOKIE)
            return {"status": "success", "message": "Senha atualizada com segurança."}
        if phase == "email_code":
            estado = resend_email_code(db, challenge_token)
            _set_preauth_cookie(response, challenge_token, _preauth_max_age(estado))
            return {**estado, "message": f"Senha atualizada. {estado['message']}"}
        status_value = "mfa_enrollment_required" if phase == "mfa_enrollment" else "mfa_required"
        return {
            "status": status_value,
            "next_step": status_value,
            "message": "Senha atualizada. Continue a proteção da conta.",
        }
    except (ChallengeError, SecureAccessError, IdentitySecurityError) as error:
        raise _challenge_error(error) from None
    finally:
        db.close()


router.include_router(_first_access_password_router)


@router.post("/mfa/setup", response_model=AuthFlowResponse)
def iniciar_mfa(
    challenge_token: str | None = Cookie(default=None, alias=PREAUTH_COOKIE),
):
    if not challenge_token:
        raise HTTPException(status_code=401, detail="O acesso inicial expirou.")
    db = SessionLocal()
    try:
        setup = begin_mfa_enrollment(db, challenge_token)
        return {
            "status": "mfa_enrollment_required",
            "next_step": "mfa_enrollment_required",
            "message": "Escaneie o QR Code e confirme o código do autenticador.",
            **setup,
        }
    except (ChallengeError, SecureAccessError, IdentitySecurityError) as error:
        raise _challenge_error(error) from None
    finally:
        db.close()


@router.post("/mfa/enroll", response_model=AuthFlowResponse)
def confirmar_mfa(
    request: MfaCodeVerification,
    challenge_token: str | None = Cookie(default=None, alias=PREAUTH_COOKIE),
):
    if not challenge_token:
        raise HTTPException(status_code=401, detail="O acesso inicial expirou.")
    db = SessionLocal()
    try:
        recovery_codes = confirm_mfa_enrollment(db, challenge_token, request.code)
        return {
            "status": "recovery_codes_required",
            "next_step": "recovery_codes_required",
            "message": "Autenticador confirmado. Salve os códigos de recuperação.",
            "recovery_codes": recovery_codes,
        }
    except (ChallengeError, SecureAccessError, IdentitySecurityError) as error:
        raise _challenge_error(error) from None
    finally:
        db.close()


@router.post("/mfa/recovery/acknowledge", response_model=AuthFlowResponse)
def confirmar_codigos_recuperacao(
    request: RecoveryCodesAcknowledgement,
    response: Response,
    challenge_token: str | None = Cookie(default=None, alias=PREAUTH_COOKIE),
):
    if not challenge_token:
        raise HTTPException(status_code=401, detail="O acesso inicial expirou.")
    db = SessionLocal()
    try:
        session_id = acknowledge_recovery_codes(db, challenge_token, request.acknowledged)
        _set_session_cookie(response, session_id)
        response.delete_cookie(PREAUTH_COOKIE)
        return {"status": "success", "message": "Conta protegida e acesso concluído."}
    except (ChallengeError, SecureAccessError, IdentitySecurityError) as error:
        raise _challenge_error(error) from None
    finally:
        db.close()


@router.post("/mfa/verify", response_model=AuthFlowResponse)
def verificar_mfa(
    request: MfaCodeVerification,
    response: Response,
    challenge_token: str | None = Cookie(default=None, alias=PREAUTH_COOKIE),
):
    if not challenge_token:
        raise HTTPException(status_code=401, detail="O desafio de autenticação expirou.")
    db = SessionLocal()
    try:
        session_id = verify_second_factor(db, challenge_token, request.code)
        _set_session_cookie(response, session_id)
        response.delete_cookie(PREAUTH_COOKIE)
        return {"status": "success", "message": "Autenticação concluída com segurança."}
    except (ChallengeError, SecureAccessError, IdentitySecurityError) as error:
        raise _challenge_error(error) from None
    finally:
        db.close()


@router.post("/email-code/verify", response_model=AuthFlowResponse)
def verificar_codigo_email(
    request: MfaCodeVerification,
    response: Response,
    challenge_token: str | None = Cookie(default=None, alias=PREAUTH_COOKIE),
):
    if not challenge_token:
        raise HTTPException(status_code=401, detail="O acesso expirou. Entre novamente.")
    db = SessionLocal()
    try:
        session_id = verify_email_code(db, challenge_token, request.code)
        _set_session_cookie(response, session_id)
        response.delete_cookie(PREAUTH_COOKIE)
        return {"status": "success", "message": "Autenticação concluída com segurança."}
    except (ChallengeError, SecureAccessError, IdentitySecurityError) as error:
        raise _challenge_error(error) from None
    finally:
        db.close()


@router.post("/email-code/resend", response_model=AuthFlowResponse)
def reenviar_codigo_email(
    response: Response,
    challenge_token: str | None = Cookie(default=None, alias=PREAUTH_COOKIE),
):
    if not challenge_token:
        raise HTTPException(status_code=401, detail="O acesso expirou. Entre novamente.")
    db = SessionLocal()
    try:
        estado = resend_email_code(db, challenge_token)
        _set_preauth_cookie(response, challenge_token, _preauth_max_age(estado))
        return estado
    except (ChallengeError, SecureAccessError, IdentitySecurityError) as error:
        raise _challenge_error(error) from None
    finally:
        db.close()
