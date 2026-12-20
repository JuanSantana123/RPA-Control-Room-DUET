# ============================================================
# SERVICE - USUÁRIOS
# ============================================================
#
# Responsabilidade:
#     Concentrar as regras de negócio relacionadas ao
#     gerenciamento dos usuários do Control Room.
#
# Este módulo NÃO registra endpoints FastAPI.
# A autorização RBAC continuará sendo responsabilidade
# do router api/auth.py.
# ============================================================

from datetime import datetime, timedelta
import logging

from fastapi import HTTPException
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from models import (
    User,
    UserRole,
    Role,
    UserAuthChallenge,
    UserSession,
)
from auth.security import (
    gerar_hash_senha,
    validar_politica_senha,
)

# ============================================================
# SEGURANÇA RBAC
# ============================================================
#
# Impede que operações sobre usuários deixem o SAVANNAZ sem
# nenhum usuário ativo capaz de administrar o próprio RBAC.
# ============================================================

from auth.rbac_safety import (
    obter_permission_ids_usuario,
    validar_admin_funcional_restante,
)
from auth.initial_password_service import (
    VALID_MINUTES,
    deliver_initial_password,
    first_access_state,
    generate_initial_password,
)
from mailer.service import is_ready as email_pronto

# Emissão centralizada de eventos estruturados de auditoria.
from core.event_logger import log_event
from schemas.auth import (
    UserCreate,
    UserPasswordUpdate,
    UserSignInUpdate,
    UserStatusUpdate,
)


# ============================================================
# ALTERAR STATUS
# ============================================================

def alterar_status_usuario_service(
    user_id: int,
    request: UserStatusUpdate,
    db: Session,
    usuario_executor: User,
):
    """
    Ativa ou desativa um usuário.

    Segurança:
        Um usuário autenticado não pode desativar a própria
        conta através desta operação administrativa.

    Mantém no banco:
        1 -> ativo
        0 -> inativo
    """

    # --------------------------------------------------------
    # IMPEDIR AUTODESATIVAÇÃO
    # --------------------------------------------------------
    #
    # Um usuário com Users:edit não deve conseguir invalidar
    # administrativamente a própria conta.
    #
    # A proteção é aplicada somente quando a operação solicitada
    # é de desativação. A ativação de outro usuário continua
    # seguindo normalmente.
    # --------------------------------------------------------

    if (
        user_id == usuario_executor.id
        and request.is_active is False
    ):
        return {
            "status": "error",
            "message": (
                "Não é permitido desativar o próprio usuário."
            ),
        }
    usuario_alvo = (
        db.query(User)
        .filter(User.id == user_id)
        .first()
    )

    if not usuario_alvo:
        return {
            "status": "error",
            "message": "Usuário não encontrado.",
        }

    # --------------------------------------------------------
    # ESTADO ANTERIOR PARA AUDITORIA
    # --------------------------------------------------------
    #
    # O estado é capturado antes de qualquer modificação para
    # permitir rastrear claramente a transição realizada.
    # --------------------------------------------------------

    status_anterior = (
        "active"
        if usuario_alvo.is_active == 1
        else "inactive"
    )
    # --------------------------------------------------------
    # PROTEÇÃO CONTRA LOCKOUT ADMINISTRATIVO
    # --------------------------------------------------------
    #
    # Se a operação solicitada for uma desativação, simulamos
    # o usuário sem nenhuma Role efetiva.
    #
    # Como somente usuários ATIVOS são considerados pela
    # proteção, isso representa corretamente o estado final:
    # esse usuário deixa de participar da administração RBAC.
    #
    # A ativação de usuário não reduz privilégios e, portanto,
    # não precisa desta validação.
    # --------------------------------------------------------

    if request.is_active is False:

        validar_admin_funcional_restante(
            db=db,
            user_id_alvo=user_id,
            role_ids_finais_usuario=set(),
        )

    # --------------------------------------------------------
    # ATUALIZAR STATUS DO USUÁRIO
    # --------------------------------------------------------
    #
    # Mantemos no banco:
    #
    #     1 -> usuário ativo
    #     0 -> usuário inativo
    # --------------------------------------------------------

    usuario_alvo.is_active = (
        1 if request.is_active else 0
    )

    # --------------------------------------------------------
    # REVOGAR CREDENCIAIS AO DESATIVAR
    # --------------------------------------------------------
    #
    # Quando o usuário é desativado, todas as sessões ainda
    # válidas são explicitamente revogadas.
    #
    # Isso inclui:
    #
    #     - sessões do Frontend (session_id);
    #     - Bearer Tokens da API (access_token).
    #
    # IMPORTANTE:
    # Ao reativar o usuário, essas credenciais NÃO são
    # restauradas. O usuário deverá autenticar novamente.
    # --------------------------------------------------------

    if usuario_alvo.is_active == 0:

        db.query(UserSession).filter(
            UserSession.user_id == usuario_alvo.id,
            UserSession.revoked == 0,
        ).update(
            {
                UserSession.revoked: 1,
            },
            synchronize_session=False,
        )

    # --------------------------------------------------------
    # CONFIRMAR TRANSAÇÃO
    # --------------------------------------------------------
    #
    # A alteração do status e, quando aplicável, a revogação
    # das credenciais são confirmadas juntas.
    # --------------------------------------------------------

    db.commit()
    db.refresh(usuario_alvo)

    # --------------------------------------------------------
    # AUDITORIA - ALTERAÇÃO DE STATUS
    # --------------------------------------------------------
    #
    # O evento é emitido somente depois que a transação foi
    # confirmada com sucesso no banco.
    #
    # Assim nunca exibimos em "Logs do sistema" uma alteração
    # que tenha falhado ou sofrido rollback.
    # --------------------------------------------------------

    usuario_esta_ativo = (
        usuario_alvo.is_active == 1
    )

    status_atual = (
        "active"
        if usuario_esta_ativo
        else "inactive"
    )

    evento = (
        "user.enabled"
        if usuario_esta_ativo
        else "user.disabled"
    )

    acao = (
        "enable"
        if usuario_esta_ativo
        else "disable"
    )

    mensagem = (
        "Usuário ativado"
        if usuario_esta_ativo
        else "Usuário desativado"
    )

    log_event(
        mensagem,
        event=evento,
        category="AUDIT",
        component="users",
        status="success",

        # Usuário que executou a ação administrativa.
        actor_user_id=usuario_executor.id,
        actor_username=usuario_executor.username,

        action=acao,

        # Usuário que sofreu a alteração.
        resource_type="user",
        resource_id=usuario_alvo.id,
        resource_name=usuario_alvo.username,

        status_before=status_anterior,
        status_after=status_atual,

        ui_visible=True,
    )

    return {
        "status": "success",
        "message": (
            "Usuário ativado com sucesso."
            if usuario_alvo.is_active == 1
            else "Usuário desativado com sucesso."
        ),
        "user": {
            "id": usuario_alvo.id,
            "username": usuario_alvo.username,
            "name": usuario_alvo.name,
            "is_active": usuario_alvo.is_active,
        },
    }


# ============================================================
# CRIAR USUÁRIO
# ============================================================

def criar_usuario_service(
    request: UserCreate,
    db: Session,
    usuario_executor: User | None = None,
):
    """
    Cria um usuário e, opcionalmente, associa uma Role.

    A criação do usuário e da associação UserRole ocorre
    dentro da mesma transação.
    """

    usuario_existente = (
        db.query(User)
        .filter(
            User.username == request.username
        )
        .first()
    )

    if usuario_existente:
        return {
            "status": "error",
            "message": "Username já cadastrado.",
        }

    # --------------------------------------------------------
    # VALIDAR POLÍTICA DE SENHA
    # --------------------------------------------------------
    #
    # A mesma política é utilizada tanto na criação quanto
    # na alteração da senha de um usuário.
    #
    # A senha somente será transformada em hash depois de
    # passar por todas as validações.
    # --------------------------------------------------------

    # Sem senha no pedido, o Lion gera uma que ninguém escolheu.
    senha = request.password if request.password is not None else generate_initial_password()

    senha_valida, mensagem_erro = validar_politica_senha(
        senha
    )

    if not senha_valida:
        return {
            "status": "error",
            "message": mensagem_erro,
        }

    # O bcrypt 5 recusa entradas acima de 72 bytes; por isso o
    # hash só é gerado depois da política de senha aprovada.
    senha_hash = gerar_hash_senha(
        senha
    )

    if request.second_factor == "email" and (not request.email or not email_pronto(db)):
        return {
            "status": "error",
            "message": _EMAIL_NAO_PRONTO if request.email else _EMAIL_OBRIGATORIO,
        }

    if request.email and _email_em_uso(db, request.email):
        return {"status": "error", "message": _EMAIL_EM_USO}

    usuario = User(
        username=request.username,
        email=request.email,
        email_normalized=request.email.lower() if request.email else None,
        second_factor=request.second_factor,
        password_hash=senha_hash,
        name=request.name,
        is_active=1,
        # A pessoa cria a própria senha no primeiro acesso.
        must_change_password=1,
        initial_password_expires_at=datetime.utcnow() + timedelta(minutes=VALID_MINUTES),
    )

    db.add(usuario)

    # Precisamos do ID antes de criar UserRole,
    # mas ainda não confirmamos a transação.
    db.flush()

    if request.role_id is not None:

        role = (
            db.query(Role)
            .filter(Role.id == request.role_id)
            .first()
        )

        if not role:
            db.rollback()

            return {
                "status": "error",
                "message": "Role não encontrada.",
            }

        usuario_role = UserRole(
            user_id=usuario.id,
            role_id=role.id,
        )

        db.add(usuario_role)

    db.commit()
    db.refresh(usuario)

    dados = {
        "id": usuario.id,
        "username": usuario.username,
        "name": usuario.name,
        "is_active": usuario.is_active,
    }
    entrega = None
    if request.password is None:
        entrega = deliver_initial_password(
            db, usuario, senha, usuario_executor,
            by_email=bool(usuario.email) and email_pronto(db),
        )

    return {
        "status": "success",
        "message": "Usuário criado com sucesso.",
        "user": dados,
        "initial_password": entrega,
    }


# ============================================================
# ALTERAR SENHA
# ============================================================

def alterar_senha_usuario_service(
    user_id: int,
    request: UserPasswordUpdate,
    db: Session,
    usuario_executor: User,
):
    """
    Altera a senha de um usuário.

    O campo recebido pelo contrato é "new_password".
    A senha é transformada em hash antes de ser persistida
    no banco de dados.
    """

    usuario_alvo = (
        db.query(User)
        .filter(User.id == user_id)
        .first()
    )

    if not usuario_alvo:
        return {
            "status": "error",
            "message": "Usuário não encontrado.",
        }

    # --------------------------------------------------------
    # --------------------------------------------------------
    # --------------------------------------------------------
    # VALIDAR POLÍTICA DA NOVA SENHA
    # --------------------------------------------------------
    #
    # O contrato UserPasswordUpdate utiliza "new_password".
    #
    # A mesma política utilizada na criação de usuários é
    # aplicada aqui antes da geração do novo hash.
    # --------------------------------------------------------

    senha_valida, mensagem_erro = validar_politica_senha(
        request.new_password
    )

    if not senha_valida:

        # --------------------------------------------------------
        # SEGURANÇA - ALTERAÇÃO DE SENHA REJEITADA
        # --------------------------------------------------------
        #
        # A nova senha não passou pela política de segurança.
        #
        # Nenhuma alteração é persistida e nenhuma sessão é
        # revogada neste cenário.
        #
        # IMPORTANTE:
        #     A senha informada nunca é enviada para o log.
        #     Registramos apenas o motivo produzido pela própria
        #     política de segurança.
        # --------------------------------------------------------

        log_event(
            f"Alteração de senha rejeitada: {mensagem_erro}",
            event="user.password.change_rejected",
            category="SECURITY",
            component="users",
            status="failed",

            actor_user_id=usuario_executor.id,
            actor_username=usuario_executor.username,

            action="password_change",

            resource_type="user",
            resource_id=usuario_alvo.id,
            resource_name=usuario_alvo.username,

            ui_visible=True,
            level=logging.WARNING,
        )

        return {
            "status": "error",
            "message": mensagem_erro,
        }

    # A senha original nunca é armazenada diretamente.
    # Somente o hash gerado é persistido no usuário.
    nova_senha_hash = gerar_hash_senha(
        request.new_password
    )




    # --------------------------------------------------------
    # ATUALIZAR SENHA
    # --------------------------------------------------------
    #
    # A nova senha já foi transformada em hash.
    # A alteração ainda não é confirmada neste ponto para que
    # a troca da senha e a revogação das credenciais façam
    # parte da mesma transação.
    # --------------------------------------------------------

    usuario_alvo.password_hash = nova_senha_hash
    # Uma redefinição administrativa entrega uma credencial temporária. O
    # próprio titular precisa substituí-la antes de obter uma nova sessão.
    usuario_alvo.must_change_password = 1
    usuario_alvo.initial_password_expires_at = None

    # --------------------------------------------------------
    # REVOGAR SESSÕES E TOKENS EXISTENTES
    # --------------------------------------------------------
    #
    # Uma alteração de senha é uma mudança de credencial.
    #
    # Todas as UserSession ainda válidas do usuário são
    # revogadas, independentemente de representarem:
    #
    #     - sessão do Frontend (session_id);
    #     - Bearer Token da API (access_token).
    #
    # Dessa forma, uma credencial obtida antes da alteração
    # da senha não continua dando acesso ao Control Room.
    # --------------------------------------------------------

    db.query(UserSession).filter(
        UserSession.user_id == usuario_alvo.id,
        UserSession.revoked == 0,
    ).update(
        {
            UserSession.revoked: 1,
        },
        synchronize_session=False,
    )

    # --------------------------------------------------------
    # CONFIRMAR TRANSAÇÃO
    # --------------------------------------------------------
    #
    # A nova senha e a revogação das sessões são persistidas
    # juntas. Assim evitamos confirmar uma operação sem a
    # outra.
    # --------------------------------------------------------

    db.commit()

    # --------------------------------------------------------
    # AUDITORIA - ALTERAÇÃO DE SENHA
    # --------------------------------------------------------
    #
    # O evento somente é registrado depois que a nova senha e
    # a revogação das sessões foram persistidas com sucesso.
    #
    # IMPORTANTE:
    #     senha, hash, token ou qualquer outro segredo nunca
    #     deve ser enviado para o log.
    # --------------------------------------------------------

    log_event(
        "Senha do usuário alterada",
        event="user.password.changed",
        category="SECURITY",
        component="users",
        status="success",

        actor_user_id=usuario_executor.id,
        actor_username=usuario_executor.username,

        action="password_change",

        resource_type="user",
        resource_id=usuario_alvo.id,
        resource_name=usuario_alvo.username,

        ui_visible=True,
    )

    return {
        "status": "success",
        "message": "Senha do usuário alterada com sucesso.",
    }


# ============================================================
# LISTAR USUÁRIOS
# ============================================================

def listar_usuarios_service(
    db: Session,
):
    """
    Lista os usuários e suas respectivas Roles.

    Mantém a estratégia de consulta existente no código
    original para preservar comportamento nesta etapa.
    """

    usuarios = (
        db.query(User)
        .order_by(User.id)
        .all()
    )

    resultado = []
    agora = datetime.utcnow()

    for user in usuarios:

        user_roles = (
            db.query(UserRole)
            .filter(
                UserRole.user_id == user.id
            )
            .all()
        )

        roles = []

        for user_role in user_roles:

            role = (
                db.query(Role)
                .filter(
                    Role.id == user_role.role_id
                )
                .first()
            )

            if role:
                roles.append(
                    {
                        "id": role.id,
                        "name": role.name,
                    }
                )

        resultado.append(
            {
                "id": user.id,
                "username": user.username,
                "name": user.name,
                "is_active": user.is_active,
                "email": user.email,
                "second_factor": user.second_factor,
                "first_access": first_access_state(user, agora),
                "roles": roles,
            }
        )

    return resultado


# ============================================================
# FORMA DE ACESSO (E-MAIL E SEGUNDO PASSO)
# ============================================================

_EMAIL_OBRIGATORIO = "Informe o e-mail para usar o código por e-mail."
_EMAIL_NAO_PRONTO = (
    "Configure e teste o envio em Administração > Configurações > "
    "E-mail antes de usar o código por e-mail."
)
_EMAIL_EM_USO = "Este e-mail já é de outro usuário."


def _email_em_uso(db: Session, email: str, exceto: int | None = None) -> bool:
    consulta = db.query(User.id).filter(User.email_normalized == email.lower())
    if exceto is not None:
        consulta = consulta.filter(User.id != exceto)
    return consulta.first() is not None


def alterar_forma_de_acesso_service(
    user_id: int,
    request: UserSignInUpdate,
    db: Session,
    usuario_executor: User,
) -> dict:
    """Troca o e-mail e o segundo passo do acesso.

    O e-mail recebe o código de acesso, então só altera quem já tem
    todas as permissões do usuário alvo: senão seria um caminho para
    entrar na conta de alguém com mais acesso.
    """

    alvo = db.query(User).filter(User.id == user_id).populate_existing().with_for_update().one_or_none()
    if alvo is None:
        raise HTTPException(status_code=404, detail="Usuário não encontrado.")
    if not obter_permission_ids_usuario(alvo, db) <= obter_permission_ids_usuario(usuario_executor, db):
        raise HTTPException(
            status_code=403, detail="Você não pode alterar o acesso de quem tem mais permissões que você."
        )
    por_email = request.second_factor == "email"
    if por_email and not request.email:
        raise HTTPException(status_code=422, detail=_EMAIL_OBRIGATORIO)
    if request.email and _email_em_uso(db, request.email, exceto=alvo.id):
        raise HTTPException(status_code=409, detail=_EMAIL_EM_USO)
    if por_email and alvo.second_factor != "email":
        if not email_pronto(db):
            raise HTTPException(status_code=409, detail=_EMAIL_NAO_PRONTO)
        if alvo.is_active == 1:
            validar_admin_funcional_restante(db=db, user_id_alvo=alvo.id, role_ids_finais_usuario=set())

    anterior = alvo.second_factor
    mudou = (alvo.email, anterior) != (request.email, request.second_factor)
    if alvo.email != request.email and alvo.initial_password_expires_at is not None:
        # A senha inicial pode ter ido para o endereço errado: deixa de valer.
        alvo.initial_password_expires_at = datetime.utcnow()
    alvo.email = request.email
    alvo.email_normalized = request.email.lower() if request.email else None
    alvo.second_factor = request.second_factor
    if anterior == "email" and not por_email:
        # Sair do e-mail nunca deixa a conta só com a senha.
        alvo.mfa_required = 1
    if mudou:
        db.query(UserAuthChallenge).filter(
            UserAuthChallenge.user_id == alvo.id, UserAuthChallenge.consumed_at.is_(None)
        ).update({UserAuthChallenge.consumed_at: datetime.utcnow()}, synchronize_session=False)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail=_EMAIL_EM_USO) from None
    if mudou:
        nomes = {"totp": "aplicativo autenticador", "email": "código por e-mail"}
        log_event(
            f"Forma de acesso alterada: {nomes[alvo.second_factor]} (antes: {nomes.get(anterior, anterior)})",
            event="user.sign_in.updated",
            category="SECURITY",
            component="users",
            status="success",
            actor_user_id=usuario_executor.id,
            actor_username=usuario_executor.username,
            action="update",
            resource_type="user",
            resource_id=alvo.id,
            resource_name=alvo.username,
            ui_visible=True,
        )
    return {
        "status": "success",
        "message": "Forma de acesso atualizada.",
        "user": {"id": alvo.id, "email": alvo.email, "second_factor": alvo.second_factor},
    }


# ============================================================
# EXCLUIR USUÁRIO
# ============================================================


def excluir_usuario_service(
    user_id: int,
    db: Session,
    usuario_executor: User,
):
    """
    Remove operacionalmente um usuário do Control Room.

    O registro de User NÃO é apagado fisicamente.

    Isso preserva referências históricas existentes em
    projetos, execuções, schedules, comentários, releases,
    bibliotecas e demais entidades que registram o usuário
    responsável por uma operação.

    A exclusão operacional executa três ações na mesma
    transação:

        1. desativa o usuário;
        2. revoga todas as sessões e Bearer Tokens;
        3. remove suas associações atuais com Roles.
    """

    # --------------------------------------------------------
    # IMPEDIR AUTOEXCLUSÃO
    # --------------------------------------------------------
    #
    # A exclusão operacional desativa o usuário, revoga suas
    # credenciais e remove suas Roles.
    #
    # Portanto, um usuário autenticado não pode executar essa
    # operação administrativa contra a própria conta.
    # --------------------------------------------------------

    if user_id == usuario_executor.id:
        return {
            "status": "error",
            "message": (
                "Não é permitido excluir o próprio usuário."
            ),
        }
    # --------------------------------------------------------
    # BUSCAR USUÁRIO
    # --------------------------------------------------------

    usuario_alvo = (
        db.query(User)
        .filter(User.id == user_id)
        .first()
    )

    if not usuario_alvo:
        return {
            "status": "error",
            "message": "Usuário não encontrado.",
        }


    # --------------------------------------------------------
    # PROTEÇÃO CONTRA LOCKOUT ADMINISTRATIVO
    # --------------------------------------------------------
    #
    # A exclusão do SAVANNAZ é operacional:
    #
    #     - desativa o usuário;
    #     - revoga suas credenciais;
    #     - remove suas Roles.
    #
    # Portanto simulamos o usuário sem Roles antes de executar
    # qualquer uma dessas alterações.
    # --------------------------------------------------------

    validar_admin_funcional_restante(
        db=db,
        user_id_alvo=user_id,
        role_ids_finais_usuario=set(),
    )

    # --------------------------------------------------------
    # DESATIVAR USUÁRIO
    # --------------------------------------------------------
    #
    # Não fazemos hard delete do registro de User.
    #
    # O ID precisa continuar existindo porque outras tabelas
    # utilizam esse usuário como referência histórica.
    # --------------------------------------------------------

    usuario_alvo.is_active = 0

    # --------------------------------------------------------
    # REVOGAR CREDENCIAIS
    # --------------------------------------------------------
    #
    # Revoga tanto:
    #
    #     - sessões do Frontend;
    #     - Bearer Tokens da API.
    #
    # Credenciais antigas não poderão voltar a ser utilizadas
    # caso o registro seja manipulado posteriormente.
    # --------------------------------------------------------

    db.query(UserSession).filter(
        UserSession.user_id == usuario_alvo.id,
        UserSession.revoked == 0,
    ).update(
        {
            UserSession.revoked: 1,
        },
        synchronize_session=False,
    )

    # --------------------------------------------------------
    # REMOVER ROLES ATUAIS
    # --------------------------------------------------------
    #
    # UserRole representa autorização atual, e não histórico.
    #
    # Ao remover operacionalmente o usuário, retiramos também
    # todas as permissões que ele recebe através das Roles.
    # --------------------------------------------------------

    db.query(UserRole).filter(
        UserRole.user_id == usuario_alvo.id
    ).delete(
        synchronize_session=False
    )

    # --------------------------------------------------------
    # CONFIRMAR TRANSAÇÃO
    # --------------------------------------------------------
    #
    # Desativação, revogação das credenciais e remoção das
    # Roles são persistidas juntas.
    # --------------------------------------------------------

    db.commit()

    return {
        "status": "success",
        "message": "Usuário excluído com sucesso.",
    }
