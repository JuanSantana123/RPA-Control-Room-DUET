"""Provisiona um superadministrador sem embutir ou registrar sua senha."""

from __future__ import annotations

import argparse
import getpass
import json
import os
import re
import secrets
import subprocess
import sys
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import TextIO

# O runtime embutido do instalador usa um arquivo ``._pth`` e, por isso, não
# inclui automaticamente o diretório pai quando este utilitário é executado
# diretamente a partir de ``app/tools``. Registre explicitamente a raiz da
# aplicação antes de carregar seus módulos locais.
APP_ROOT = Path(__file__).resolve().parents[1]
if str(APP_ROOT) not in sys.path:
    sys.path.insert(0, str(APP_ROOT))

from sqlalchemy.orm import Session

from auth.security import gerar_hash_senha, validar_politica_senha
from models import Permission, Role, RolePermission, User, UserRole


ADMIN_ROLE_NAME = "Administrador"
USERNAME_PATTERN = re.compile(r"^[A-Za-z0-9._-]{3,64}$")


@dataclass(frozen=True, slots=True)
class ProvisioningResult:
    user_id: int
    created: bool
    password_changed: bool
    role_created: bool
    permissions_added: int


def _validate_inputs(username: str, display_name: str, password: str) -> None:
    if not USERNAME_PATTERN.fullmatch(username):
        raise ValueError("O usuário deve ter entre 3 e 64 caracteres alfanuméricos, ponto, hífen ou sublinhado.")
    if not display_name.strip():
        raise ValueError("O nome de exibição é obrigatório.")
    valid, message = validar_politica_senha(password)
    if not valid:
        raise ValueError(message or "A senha não atende à política de segurança.")


def provision_superadmin(
    session: Session,
    username: str,
    display_name: str,
    password: str,
    *,
    update_password: bool = False,
    must_change_password: bool = False,
) -> ProvisioningResult:
    """Garante usuário ativo, papel Administrador e catálogo completo de permissões."""

    username = username.strip()
    display_name = display_name.strip()
    _validate_inputs(username, display_name, password)

    try:
        role = session.query(Role).filter(Role.name == ADMIN_ROLE_NAME).one_or_none()
        role_created = role is None
        if role is None:
            role = Role(
                name=ADMIN_ROLE_NAME,
                description="Superadministradores do SAVANNAZ Lion com acesso ao catálogo completo de permissões.",
            )
            session.add(role)
            session.flush()

        user = session.query(User).filter(User.username == username).one_or_none()
        created = user is None
        password_changed = created or update_password
        if user is None:
            user = User(
                username=username,
                password_hash=gerar_hash_senha(password),
                name=display_name,
                is_active=1,
                must_change_password=1 if must_change_password else 0,
                mfa_required=1,
                mfa_enabled=0,
            )
            session.add(user)
            session.flush()
        else:
            user.name = display_name
            user.is_active = 1
            user.mfa_required = 1
            if update_password:
                user.password_hash = gerar_hash_senha(password)
                user.must_change_password = 1 if must_change_password else 0

        user_role = session.query(UserRole).filter(
            UserRole.user_id == user.id,
            UserRole.role_id == role.id,
        ).one_or_none()
        if user_role is None:
            session.add(UserRole(user_id=user.id, role_id=role.id))

        existing_permission_ids = {
            permission_id
            for (permission_id,) in session.query(RolePermission.permission_id).filter(
                RolePermission.role_id == role.id,
            ).all()
        }
        permissions_added = 0
        for permission in session.query(Permission).all():
            if permission.id in existing_permission_ids:
                continue
            session.add(RolePermission(role_id=role.id, permission_id=permission.id))
            permissions_added += 1

        session.commit()
        return ProvisioningResult(
            user_id=user.id,
            created=created,
            password_changed=password_changed,
            role_created=role_created,
            permissions_added=permissions_added,
        )
    except Exception:
        session.rollback()
        raise


def write_private_credentials(destination: Path, username: str, password: str) -> None:
    """Grava a credencial uma única vez com permissões restritas ao usuário atual."""

    destination = destination.resolve()
    destination.parent.mkdir(parents=True, exist_ok=True)
    temporary: Path | None = None
    placeholder_created = False
    payload = {"username": username, "password": password}
    try:
        with tempfile.NamedTemporaryFile(
            mode="w",
            encoding="utf-8",
            dir=destination.parent,
            prefix=".savannaz-credential-",
            suffix=".tmp",
            delete=False,
        ) as stream:
            temporary = Path(stream.name)
            json.dump(payload, stream, ensure_ascii=False, indent=2)
            stream.write("\n")
            stream.flush()
            os.fsync(stream.fileno())
        _apply_private_permissions(temporary)
        descriptor = os.open(destination, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
        os.close(descriptor)
        placeholder_created = True
        os.replace(temporary, destination)
        placeholder_created = False
        _apply_private_permissions(destination)
    finally:
        if temporary is not None and temporary.exists():
            temporary.unlink()
        if placeholder_created and destination.exists():
            destination.unlink()


def provision_superadmin_with_credential(
    session: Session,
    username: str,
    display_name: str,
    password: str,
    destination: Path,
    *,
    update_password: bool = False,
    must_change_password: bool = False,
) -> ProvisioningResult:
    """Protege a credencial antes de efetivar uma senha que o operador não conhece."""

    destination = destination.resolve()
    write_private_credentials(destination, username, password)
    try:
        result = provision_superadmin(
            session,
            username,
            display_name,
            password,
            update_password=update_password,
            must_change_password=must_change_password,
        )
    except Exception:
        destination.unlink(missing_ok=True)
        raise
    if not result.password_changed:
        destination.unlink(missing_ok=True)
    return result


def _windows_identity() -> str:
    result = subprocess.run(["whoami.exe"], capture_output=True, text=True, check=False)
    identity = result.stdout.strip()
    if result.returncode != 0 or not identity:
        raise RuntimeError("Não foi possível identificar o usuário do Windows para proteger a credencial.")
    return identity


def _apply_private_permissions(path: Path) -> None:
    os.chmod(path, 0o600)
    if os.name != "nt":
        return
    identity = _windows_identity()
    result = subprocess.run(
        ["icacls.exe", str(path), "/inheritance:r", "/grant:r", f"{identity}:(F)", "/Q"],
        capture_output=True,
        text=True,
        check=False,
    )
    if result.returncode != 0:
        raise RuntimeError("Não foi possível restringir a ACL do arquivo de credenciais.")


def credential_file_is_private(path: Path) -> bool:
    if os.name != "nt":
        return path.stat().st_mode & 0o077 == 0

    environment = os.environ.copy()
    environment["SAVANNAZ_CREDENTIAL_PATH"] = str(path.resolve())
    script = (
        "$current=[Security.Principal.WindowsIdentity]::GetCurrent().Name;"
        "$rules=@((Get-Acl -LiteralPath $env:SAVANNAZ_CREDENTIAL_PATH).Access | "
        "Where-Object {$_.AccessControlType -eq 'Allow'} | "
        "ForEach-Object {$_.IdentityReference.Value});"
        "@{current=$current;rules=$rules} | ConvertTo-Json -Compress"
    )
    result = subprocess.run(
        ["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", script],
        capture_output=True,
        text=True,
        env=environment,
        check=False,
    )
    if result.returncode != 0:
        return False
    try:
        payload = json.loads(result.stdout)
    except json.JSONDecodeError:
        return False
    rules = payload.get("rules", [])
    if isinstance(rules, str):
        rules = [rules]
    return bool(rules) and set(rules) == {payload.get("current")}


def default_credential_path() -> Path:
    local_app_data = os.getenv("LOCALAPPDATA")
    base = Path(local_app_data) if local_app_data else Path.home() / ".savannaz"
    return base / "SAVANNAZ" / "credentials" / "initial-superadmin.json"


def _password_from_prompt() -> str:
    password = getpass.getpass("Senha do superadministrador: ")
    confirmation = getpass.getpass("Confirme a senha: ")
    if password != confirmation:
        raise ValueError("As senhas informadas não conferem.")
    return password


def password_from_stdin(stream: TextIO) -> str:
    password = stream.readline().rstrip("\r\n")
    if not password:
        raise ValueError("A senha do superadministrador não foi recebida pelo canal protegido.")
    return password


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Cria ou sincroniza o superadministrador do SAVANNAZ Lion.")
    parser.add_argument("--username", default="superadmin")
    parser.add_argument("--name", default="Superadministrador")
    password_source = parser.add_mutually_exclusive_group()
    password_source.add_argument("--generate", action="store_true", help="Gera uma senha forte e a grava em arquivo privado.")
    password_source.add_argument("--password-stdin", action="store_true", help=argparse.SUPPRESS)
    parser.add_argument("--update-password", action="store_true", help="Substitui explicitamente a senha de uma conta existente.")
    parser.add_argument(
        "--must-change-password",
        action="store_true",
        help="Exige que a senha temporária seja substituída no primeiro acesso.",
    )
    parser.add_argument("--credential-output", type=Path, help="Destino fora do repositório para a credencial gerada.")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    password = (
        "Sv!9-" + secrets.token_urlsafe(24)
        if args.generate
        else password_from_stdin(sys.stdin)
        if args.password_stdin
        else _password_from_prompt()
    )

    destination = (args.credential_output or default_credential_path()).resolve() if args.generate else None
    if destination is not None:
        repository_root = Path(__file__).resolve().parents[1]
        if destination == repository_root or repository_root in destination.parents:
            raise ValueError("A credencial deve ser gravada fora do repositório.")

    from database import SessionLocal

    with SessionLocal() as session:
        if destination is not None:
            result = provision_superadmin_with_credential(
                session,
                args.username,
                args.name,
                password,
                destination,
                update_password=args.update_password,
                must_change_password=args.must_change_password,
            )
        else:
            result = provision_superadmin(
                session,
                args.username,
                args.name,
                password,
                update_password=args.update_password,
                must_change_password=args.must_change_password,
            )

    if destination is not None and result.password_changed:
        print(f"Credencial inicial protegida em: {destination}")

    action = "criado" if result.created else "sincronizado"
    print(f"Superadministrador {action}; {result.permissions_added} permissões adicionadas.")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (ValueError, RuntimeError) as error:
        print(f"Falha: {error}", file=sys.stderr)
        raise SystemExit(2) from None
