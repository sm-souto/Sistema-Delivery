from __future__ import annotations

import logging
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from supabase import Client

from models.user_model import (
    UserProfile,
    validate_email,
    validate_password,
    validate_profile_data,
)
from services.local_db import DEMO_EMAIL, LocalDatabase
from services.supabase_client import create_supabase_client, is_supabase_configured

logger = logging.getLogger(__name__)


class AuthController:
    """Gerencia autenticacao (Supabase Auth ou SQLite local), sessao e perfil."""

    def __init__(self, local_db: LocalDatabase | None = None) -> None:
        self.usuario_atual: UserProfile | None = None
        if local_db is not None:
            self.mode = "local"
            self.local_db: LocalDatabase | None = local_db
            self.client: Client | None = None
        elif is_supabase_configured():
            self.mode = "supabase"
            self.client = create_supabase_client()
            self.local_db = None
        else:
            self.mode = "local"
            self.local_db = LocalDatabase()
            self.client = None

    def is_authenticated(self) -> bool:
        """Verifica se ha um usuario autenticado valido na sessao."""
        return self.usuario_atual is not None and bool(self.usuario_atual.user_id)

    def require_auth(self) -> str:
        """Retorna o user_id autenticado ou lanca PermissionError."""
        if not self.is_authenticated() or self.usuario_atual is None:
            raise PermissionError("Usuário não autenticado.")
        return self.usuario_atual.user_id

    def _ensure_profile(
        self,
        user_id: str,
        email: str,
        fallback_nome: str = "",
        fallback_telefone: str = "",
        fallback_endereco: str = "",
    ) -> UserProfile:
        """Carrega o perfil do usuario em public.perfis ou cria caso ainda nao exista."""
        assert self.client is not None
        response = (
            self.client.table("perfis")
            .select("*")
            .eq("user_id", user_id)
            .limit(1)
            .execute()
        )
        rows = response.data or []
        if rows:
            return UserProfile.from_dict(rows[0], email=email)

        nome_inicial = (fallback_nome or email.split("@")[0] or "Cliente").strip()[:80]
        if len(nome_inicial) < 2:
            nome_inicial = "Cliente"

        payload = {
            "user_id": user_id,
            "nome": nome_inicial,
            "telefone": (fallback_telefone or "").strip()[:25],
            "endereco": (fallback_endereco or "").strip()[:200],
        }
        created = self.client.table("perfis").insert(payload).execute()
        created_rows = created.data or []
        if created_rows:
            return UserProfile.from_dict(created_rows[0], email=email)

        return UserProfile(
            id="",
            user_id=user_id,
            email=email,
            nome=nome_inicial,
            telefone=payload["telefone"],
            endereco=payload["endereco"],
        )

    def login(self, email: str, password: str) -> tuple[bool, str]:
        """Autentica o usuario no modo ativo (Supabase ou local)."""
        ok_email, email_result = validate_email(email)
        if not ok_email or not password:
            return False, "E-mail ou senha inválidos."

        if self.mode == "local":
            assert self.local_db is not None
            try:
                if email_result == DEMO_EMAIL:
                    self.local_db.ensure_demo_account()
                auth_data = self.local_db.authenticate_user(email_result, password)
                if not auth_data:
                    return False, "E-mail ou senha inválidos."
                self.usuario_atual = UserProfile.from_dict(
                    auth_data["perfil"], email=auth_data["email"]
                )
                return True, "Login realizado com sucesso!"
            except Exception as exc:
                logger.exception("Erro ao autenticar no banco local: %s", exc)
                return False, "Não foi possível realizar o login no momento."

        try:
            assert self.client is not None
            res = self.client.auth.sign_in_with_password(
                {"email": email_result, "password": password}
            )
        except Exception as exc:
            logger.warning("Falha de autenticacao no Supabase: %s", type(exc).__name__)
            return False, "E-mail ou senha inválidos."

        if not res or not res.user or not res.session:
            return False, "E-mail ou senha inválidos."

        metadata = res.user.user_metadata or {}
        try:
            self.usuario_atual = self._ensure_profile(
                user_id=str(res.user.id),
                email=str(res.user.email or email_result),
                fallback_nome=str(metadata.get("nome", "")),
                fallback_telefone=str(metadata.get("telefone", "")),
                fallback_endereco=str(metadata.get("endereco", "")),
            )
            return True, "Login realizado com sucesso!"
        except Exception as exc:
            logger.exception("Erro ao carregar perfil no Supabase: %s", exc)
            self.logout()
            return False, "Não foi possível carregar seu perfil no momento. Tente novamente."

    def login_demo(self) -> tuple[bool, str]:
        """Autentica rapidamente na conta demo quando em modo local."""
        if self.mode != "local" or self.local_db is None:
            return False, "Acesso demo disponível apenas no modo local."
        try:
            auth_data = self.local_db.ensure_demo_account()
            self.usuario_atual = UserProfile.from_dict(
                auth_data["perfil"], email=auth_data["email"]
            )
            return True, "Bem-vindo à conta demo do SaborExpress!"
        except Exception as exc:
            logger.exception("Erro ao entrar na conta demo: %s", exc)
            return False, "Não foi possível iniciar a conta demo no momento."

    def register(
        self,
        nome: str,
        email: str,
        password: str,
        telefone: str = "",
        endereco: str = "",
    ) -> tuple[bool, str]:
        """Cria uma nova conta e registra o perfil do usuario."""
        ok_profile, msg_profile = validate_profile_data(nome, telefone, endereco)
        if not ok_profile:
            return False, msg_profile

        ok_email, email_result = validate_email(email)
        if not ok_email:
            return False, email_result

        ok_pwd, msg_pwd = validate_password(password)
        if not ok_pwd:
            return False, msg_pwd

        nome_limpo = nome.strip()
        tel_limpo = (telefone or "").strip()
        end_limpo = (endereco or "").strip()

        if self.mode == "local":
            assert self.local_db is not None
            try:
                auth_data = self.local_db.register_user(
                    email=email_result,
                    password=password,
                    nome=nome_limpo,
                    telefone=tel_limpo,
                    endereco=end_limpo,
                )
                self.usuario_atual = UserProfile.from_dict(
                    auth_data["perfil"], email=auth_data["email"]
                )
                return True, "Conta criada com sucesso! Bem-vindo ao sistema."
            except ValueError as exc:
                return False, str(exc)
            except Exception as exc:
                logger.exception("Erro ao cadastrar usuario local: %s", exc)
                return False, "Não foi possível criar a conta no momento."

        try:
            assert self.client is not None
            res = self.client.auth.sign_up(
                {
                    "email": email_result,
                    "password": password,
                    "options": {
                        "data": {
                            "nome": nome_limpo,
                            "telefone": tel_limpo,
                            "endereco": end_limpo,
                        }
                    },
                }
            )
        except Exception as exc:
            logger.warning("Falha ao cadastrar usuario no Supabase: %s", type(exc).__name__)
            return False, "Não foi possível criar a conta. Verifique os dados ou use outro e-mail."

        if not res or not res.user:
            return False, "Não foi possível concluir o cadastro. Tente novamente."

        if res.session is None:
            return (
                True,
                "Cadastro realizado! Se a confirmação por e-mail estiver ativa, confirme sua caixa de entrada e faça login.",
            )

        try:
            self.usuario_atual = self._ensure_profile(
                user_id=str(res.user.id),
                email=str(res.user.email or email_result),
                fallback_nome=nome_limpo,
                fallback_telefone=tel_limpo,
                fallback_endereco=end_limpo,
            )
            return True, "Conta criada com sucesso! Bem-vindo ao sistema."
        except Exception as exc:
            logger.exception("Erro ao inicializar perfil no Supabase: %s", exc)
            self.logout()
            return False, "Conta criada, mas não foi possível inicializar seu perfil. Faça login novamente."

    def update_profile(self, nome: str, telefone: str, endereco: str) -> tuple[bool, str]:
        """Atualiza os dados do perfil do usuario autenticado."""
        if not self.is_authenticated() or self.usuario_atual is None:
            return False, "Faça login para editar o perfil."

        ok, msg = validate_profile_data(nome, telefone, endereco)
        if not ok:
            return False, msg

        payload = {
            "nome": nome.strip(),
            "telefone": (telefone or "").strip(),
            "endereco": (endereco or "").strip(),
        }

        try:
            user_id = self.require_auth()
            if self.mode == "local":
                assert self.local_db is not None
                row = self.local_db.update_profile(
                    user_id=user_id,
                    nome=payload["nome"],
                    telefone=payload["telefone"],
                    endereco=payload["endereco"],
                )
                if row:
                    self.usuario_atual = UserProfile.from_dict(row, email=self.usuario_atual.email)
                else:
                    self.usuario_atual.nome = payload["nome"]
                    self.usuario_atual.telefone = payload["telefone"]
                    self.usuario_atual.endereco = payload["endereco"]
                return True, "Perfil atualizado com sucesso!"

            assert self.client is not None
            res = (
                self.client.table("perfis")
                .update(payload)
                .eq("user_id", user_id)
                .execute()
            )
            rows = res.data or []
            if rows:
                self.usuario_atual = UserProfile.from_dict(rows[0], email=self.usuario_atual.email)
            else:
                self.usuario_atual.nome = payload["nome"]
                self.usuario_atual.telefone = payload["telefone"]
                self.usuario_atual.endereco = payload["endereco"]
            return True, "Perfil atualizado com sucesso!"
        except Exception as exc:
            logger.exception("Erro ao atualizar perfil: %s", exc)
            return False, "Não foi possível atualizar o perfil no momento. Tente novamente."

    def logout(self) -> tuple[bool, str]:
        """Encerra a sessao atual e limpa os dados da memoria."""
        if self.mode == "local":
            self.usuario_atual = None
            return True, "Sessão encerrada com sucesso."

        try:
            if self.client is not None:
                self.client.auth.sign_out()
        except Exception as exc:
            logger.warning("Aviso ao encerrar sessao Supabase: %s", type(exc).__name__)
        finally:
            self.usuario_atual = None
            self.client = create_supabase_client()
        return True, "Sessão encerrada com sucesso."
