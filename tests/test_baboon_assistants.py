"""Regras de acesso e contrato dos Assistentes (SAVANNAZ Baboon).

Cobre: papéis por assistente conferidos em toda pergunta e em todo
download, assistente não publicado invisível, divisão create/manage,
download só de referência devolvida na conversa da própria pessoa,
fonte desligada do assistente, limite por minuto, erro do provedor
sem detalhe bruto, chave de API nunca serializada, contrato das
respostas HTTP, pastas (árvore), provedor no formato OpenAI, nomes
das ferramentas e o modo responder (o código da fonte responde).

Nada aqui chama a API real: provedor, Vault e Fontes são simulados.
"""

import io
import json
import os
import shutil
import tempfile
import unittest
import zipfile
from unittest import mock

os.environ.setdefault("DATABASE_URL", "postgresql://savannaz_test:savannaz_test@127.0.0.1:1/savannaz_test")

from sqlalchemy import create_engine, event
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.ext.compiler import compiles
from sqlalchemy.orm import sessionmaker

from baboon import ai_provider, provider_template, sources
from baboon import assistants_service as service
from core.timezone import local_now_naive
from models import (
    Agent,
    BaboonAiProvider,
    BaboonAssistant,
    BaboonAssistantAuditEvent,
    BaboonAssistantRun,
    BaboonAssistantRunStep,
    BaboonAiPrice,
    BaboonAiBudget,
    BaboonAiUsage,
    BaboonAssistantDevice,
    BaboonAssistantReleaseDevice,
    BaboonAssistantFolder,
    BaboonAssistantRelease,
    BaboonAssistantRole,
    BaboonAssistantDefaults,
    BaboonPdfReaderPackage,
    BaboonAssistantSettings,
    BaboonAssistantSource,
    BaboonAssistantKnowledge,
    BaboonChatAttachment,
    BaboonConversation,
    BaboonKnowledgeBase,
    BaboonVectorCleanup,
    BaboonVectorStore,
    BaboonKnowledgeBaseRole,
    BaboonKnowledgeChunk,
    BaboonKnowledgeDocument,
    BaboonMcpOauthState,
    BaboonMcpServer,
    BaboonMcpServerDevice,
    BaboonMcpUserToken,
    BaboonAssistantMcpServer,
    BaboonMessage,
    BaboonMessageReference,
    BaboonSource,
    BaboonSourceVersion,
    Base,
    EmailSettings,
    GlobalVariable,
    GlobalVariableEvent,
    LocaleSettings,
    Permission,
    Role,
    RolePermission,
    User,
    UserRole,
    VaultCredential,
    VaultField,
    VaultFolder,
)
from schemas.baboon_assistants import (
    AskResult,
    AssistantAdminItem,
    AssistantAuditItem,
    AssistantPublicItem,
    AssistantSettings,
    AssistantSettingsSave,
    ConversationDetail,
    FolderItem,
    ProviderItem,
    SourceItem,
    SourceVersionItem,
)


SHA = "a" * 64


def _cifrar(valor, associated_data=""):
    return f"cifrado::{associated_data}::{valor[::-1]}"


def _decifrar(valor, associated_data=""):
    prefixo = f"cifrado::{associated_data}::"
    if not valor.startswith(prefixo):
        raise ValueError("associated data diferente")
    return valor[len(prefixo):][::-1]


# Máquina de IA falsa (Device com Função IA): publicar exige uma.
MAQUINA = "ia-teste"


def criar_maquina_ia(db, agent_id, **campos):
    dados = dict(
        agent_id=agent_id, agent_token_hash=f"h-{agent_id}", agent_token_encrypted="cifrado",
        name=f"VM {agent_id}", host="10.0.0.1", port=8443, tls_cert_sha256="ab" * 32,
        rpa_directory="C:/rpa", status="online", accepting_work=True, workload_role="ai",
        last_heartbeat=local_now_naive(), session_status="unknown", display_supported=[], is_active=1,
    )
    dados.update(campos)
    db.add(Agent(**dados))
    db.commit()


@compiles(JSONB, "sqlite")
def _jsonb_no_sqlite(_type, _compiler, **_kw):
    return "JSON"


def _preparar_sqlite(conexao, _registro):
    # Igual ao PostgreSQL: ON DELETE CASCADE de verdade.
    conexao.execute("PRAGMA foreign_keys=ON")
    # btrim existe no PostgreSQL (CHECK da tabela de Devices); no SQLite não.
    conexao.create_function("btrim", 1, lambda v: v.strip() if v else v)


class AssistantsServiceTests(unittest.TestCase):
    def setUp(self):
        self.engine = create_engine("sqlite+pysqlite:///:memory:")
        event.listen(self.engine, "connect", _preparar_sqlite)
        Base.metadata.create_all(
            self.engine,
            tables=[
                EmailSettings.__table__,
                LocaleSettings.__table__,
                User.__table__,
                Role.__table__,
                UserRole.__table__,
                Permission.__table__,
                RolePermission.__table__,
                VaultFolder.__table__,
                VaultCredential.__table__,
                VaultField.__table__,
                GlobalVariable.__table__,
                GlobalVariableEvent.__table__,
                BaboonAiProvider.__table__,
                BaboonSource.__table__,
                BaboonSourceVersion.__table__,
                BaboonAssistantFolder.__table__,
                BaboonVectorStore.__table__,
                BaboonVectorCleanup.__table__,
                BaboonKnowledgeBase.__table__,
                BaboonKnowledgeBaseRole.__table__,
                BaboonKnowledgeDocument.__table__,
                BaboonKnowledgeChunk.__table__,
                BaboonAssistant.__table__,
                BaboonAssistantKnowledge.__table__,
                BaboonChatAttachment.__table__,
                BaboonAssistantRelease.__table__,
                BaboonAssistantRole.__table__,
                BaboonAssistantSource.__table__,
                BaboonConversation.__table__,
                BaboonMessage.__table__,
                BaboonMessageReference.__table__,
                BaboonAssistantAuditEvent.__table__,
                BaboonAssistantRun.__table__,
                BaboonAssistantRunStep.__table__,
                BaboonAiPrice.__table__,
                BaboonAiBudget.__table__,
                BaboonAiUsage.__table__,
                BaboonAssistantSettings.__table__,
                BaboonAssistantDefaults.__table__,
                BaboonPdfReaderPackage.__table__,
                Agent.__table__,
                BaboonAssistantDevice.__table__,
                BaboonAssistantReleaseDevice.__table__,
                BaboonMcpServer.__table__,
                BaboonMcpServerDevice.__table__,
                BaboonMcpUserToken.__table__,
                BaboonMcpOauthState.__table__,
                BaboonAssistantMcpServer.__table__,
            ],
        )
        self.db = sessionmaker(bind=self.engine)()
        # Banco de quem já usava o sistema: a leitura continua no Lion.
        # O padrão de instalação nova é testado em test_baboon_document_remote.
        self.db.add(BaboonAssistantDefaults(id=1, pdf_reader_location="lion"))
        self.db.flush()

        self.patches = [
            mock.patch.object(service, "criptografar", _cifrar),
            mock.patch.object(service, "descriptografar", _decifrar),
        ]
        for patch in self.patches:
            patch.start()

        self.rh = self._role("RH", [("Assistants", "use")])
        self.vendas = self._role("Vendas", [("Assistants", "use")])
        self.criador_role = self._role("Criador", [("Assistants", "create")])
        self.ti = self._role("TI", [("Assistants", "manage"), ("Assistants", "use")])

        self.ana = self._user("ana", self.rh)
        self.bruno = self._user("bruno", self.vendas)
        self.carla = self._user("carla", self.criador_role)
        self.dani = self._user("dani", self.criador_role)
        self.admin = self._user("admin", self.ti)

        self.provedor = service.salvar_provedor(
            self.db, self.admin, provider_id=None, name="Claude", kind="anthropic",
            model="claude-opus-5-5", api_key="sk-ant-teste-123",
        )
        self.fonte = service.salvar_fonte(
            self.db, self.admin, source_id=None, name="Pasta RH", description=None,
            config={"pasta": "x"}, vault_credential_id=None,
        )
        self.db.add(
            BaboonSourceVersion(
                source_id=self.fonte.id, version_number=1, sha256=SHA, size_bytes=10,
                original_filename="rh.zip", published_by_user_id=self.admin.id,
                published_at=service._utcnow(),
            )
        )
        self.db.commit()
        criar_maquina_ia(self.db, MAQUINA)
        self.assistente = service.salvar_assistente(
            self.db, self.admin, assistant_id=None, name="Assistente RH", description="Dúvidas de RH",
            instructions="Responda curto.", provider_id=self.provedor.id,
            role_ids=[self.rh.id], source_ids=[self.fonte.id], ai_device_ids=[MAQUINA],
        )
        service.publicar_assistente(self.db, self.admin, self.assistente.id, True)

        self.buscas = []
        self.downloads = []
        self.respostas = []

        self.tempos_das_fontes = []

        def fake_ferramenta(sha, nome, permitidas, texto, config, credencial, timeout=20, executor=None, age=False):
            self.buscas.append((sha, texto, config, nome, list(permitidas)))
            self.tempos_das_fontes.append(("ferramenta", timeout))
            return sources.ToolOutput(
                resultados=[
                    sources.SearchResult("Férias: 30 dias.", "Politicas/ferias.pdf", "ref-ferias"),
                    sources.SearchResult("Outro trecho de férias.", "Politicas/ferias.pdf", "ref-ferias"),
                    sources.SearchResult("Vale refeição.", "Beneficios/vr.docx", "ref-vr"),
                ]
            )

        def fake_baixar(sha, referencia, config, credencial, timeout=60, executor=None):
            self.downloads.append(referencia)
            self.tempos_das_fontes.append(("baixar", timeout))
            return ("ferias.pdf", b"%PDF-teste")

        def fake_responder(**kwargs):
            # Simula a IA chamando a primeira ferramenta e citando o 1º trecho.
            self.respostas.append(kwargs)
            trechos = []
            if kwargs["tools"]:
                saida = kwargs["executar"](kwargs["tools"][0].name, "férias")
                trechos = saida.excerpts
            return ai_provider.Answer(
                text="São 30 dias de férias.", excerpts=trechos, cited_indexes={0},
                model=kwargs["model"], tool_calls=1 if kwargs["tools"] else 0,
            )

        # Limpeza (e não tearDown): as trocas feitas pelas classes filhas
        # precisam ser desfeitas antes destas, senão a função falsa fica para
        # os próximos arquivos de teste.
        self.addCleanup(lambda: [patch.stop() for patch in reversed(self.patches)])
        self.patches += [
            mock.patch.object(service.sources, "executar_ferramenta", fake_ferramenta),
            mock.patch.object(service.sources, "baixar", fake_baixar),
            mock.patch.object(service.ai_provider, "responder", fake_responder),
        ]
        for patch in self.patches[2:]:
            patch.start()

    def tearDown(self):
        self.db.close()
        self.engine.dispose()

    # ------------------------------------------------------------ auxiliares

    def _role(self, name, permissions):
        role = Role(name=name)
        self.db.add(role)
        self.db.flush()
        for resource, action in permissions:
            permission = (
                self.db.query(Permission)
                .filter(Permission.resource == resource, Permission.action == action)
                .first()
            )
            if not permission:
                permission = Permission(resource=resource, action=action)
                self.db.add(permission)
                self.db.flush()
            self.db.add(RolePermission(role_id=role.id, permission_id=permission.id))
        self.db.commit()
        return role

    def _user(self, username, role):
        user = User(username=username, name=username, password_hash="test-only", is_active=1)
        self.db.add(user)
        self.db.flush()
        self.db.add(UserRole(user_id=user.id, role_id=role.id))
        self.db.commit()
        return user

    def _status(self, funcao):
        with self.assertRaises(service.AssistantServiceError) as contexto:
            funcao()
        return contexto.exception.status_code

    def _perguntar(self, usuario, conversa=None, pergunta="Quantos dias de férias?"):
        return service.enviar_pergunta(
            self.db, usuario, assistant_id=self.assistente.id, conversation_id=conversa, question=pergunta,
        )

    # ------------------------------------------------------------ acesso

    def test_so_quem_tem_o_papel_ve_e_pergunta(self):
        self.assertEqual([a.id for a in service.assistentes_disponiveis(self.db, self.ana)], [self.assistente.id])
        self.assertEqual(service.assistentes_disponiveis(self.db, self.bruno), [])
        self.assertEqual(self._status(lambda: self._perguntar(self.bruno)), 404)
        self.assertEqual(self.buscas, [])

    def test_assistente_nao_publicado_fica_invisivel(self):
        service.publicar_assistente(self.db, self.admin, self.assistente.id, False)
        self.assertEqual(service.assistentes_disponiveis(self.db, self.ana), [])
        self.assertEqual(self._status(lambda: self._perguntar(self.ana)), 404)

    def test_novo_assistente_nasce_nao_publicado(self):
        novo = service.salvar_assistente(
            self.db, self.carla, assistant_id=None, name="Novo", description=None, instructions="",
            provider_id=None, role_ids=[], source_ids=[],
        )
        self.assertFalse(novo.published)

    def test_tirar_o_papel_vale_na_proxima_pergunta(self):
        resultado = self._perguntar(self.ana)
        conversa = resultado["conversation"]["id"]
        service.salvar_assistente(
            self.db, self.admin, assistant_id=self.assistente.id, name="Assistente RH", description=None,
            instructions="", provider_id=self.provedor.id, role_ids=[self.vendas.id], source_ids=[self.fonte.id],
        )
        self.assertEqual(self._status(lambda: self._perguntar(self.ana, conversa)), 404)
        self.assertEqual(self._status(lambda: service.obter_conversa(self.db, self.ana, conversa)), 404)

    # ------------------------------------------------------------ create x manage

    def test_create_edita_so_os_proprios(self):
        da_carla = service.salvar_assistente(
            self.db, self.carla, assistant_id=None, name="Da Carla", description=None, instructions="",
            provider_id=None, role_ids=[], source_ids=[],
        )
        self.assertEqual(
            self._status(
                lambda: service.salvar_assistente(
                    self.db, self.dani, assistant_id=da_carla.id, name="Tomado", description=None,
                    instructions="", provider_id=None, role_ids=[], source_ids=[],
                )
            ),
            403,
        )
        # manage edita qualquer um
        service.salvar_assistente(
            self.db, self.admin, assistant_id=da_carla.id, name="Revisado", description=None,
            instructions="", provider_id=None, role_ids=[], source_ids=[],
        )

    def test_publicar_exige_provedor(self):
        sem_provedor = service.salvar_assistente(
            self.db, self.admin, assistant_id=None, name="Sem provedor", description=None, instructions="",
            provider_id=None, role_ids=[self.rh.id], source_ids=[],
        )
        self.assertEqual(
            self._status(lambda: service.publicar_assistente(self.db, self.admin, sem_provedor.id, True)), 422
        )

    def test_publicar_bloqueia_fonte_sem_versao(self):
        vazia = service.salvar_fonte(
            self.db, self.admin, source_id=None, name="Documentos vazios", description=None,
            config={}, vault_credential_id=None,
        )
        assistente = service.salvar_assistente(
            self.db, self.admin, assistant_id=None, name="Com fonte vazia", description=None, instructions="",
            provider_id=self.provedor.id, role_ids=[self.rh.id], source_ids=[self.fonte.id, vazia.id],
        )
        with self.assertRaises(service.AssistantServiceError) as contexto:
            service.publicar_assistente(self.db, self.admin, assistente.id, True)
        self.assertEqual(contexto.exception.status_code, 422)
        self.assertIn("Documentos vazios", contexto.exception.message)
        self.assertFalse(self.db.get(type(assistente), assistente.id).published)
        # Despublicar continua livre, mesmo com fonte sem versão.
        service.publicar_assistente(self.db, self.admin, assistente.id, False)

    def test_auditoria_nao_guarda_o_texto_da_pergunta(self):
        self._perguntar(self.ana, pergunta="Estou doente, posso pedir afastamento?")
        textos = " ".join((e.detail or "") for e in self.db.query(BaboonAssistantAuditEvent).all())
        self.assertNotIn("doente", textos)
        self.assertNotIn("pergunta=", textos)

    def test_auditoria_mostra_nomes_atuais(self):
        self._perguntar(self.ana)
        itens, _ = service.listar_auditoria(self.db, event="chat.ask")
        assistentes, _ = service.nomes_da_auditoria(self.db, itens)
        self.assertEqual(assistentes, {self.assistente.id: "Assistente RH"})
        self.assertEqual(service.nomes_da_auditoria(self.db, [])[0], {})
        item = AssistantAuditItem(
            id=1, created_at=service._utcnow(), event="x", outcome="ok", actor_user_id=None,
            actor_username=None, assistant_id=99, assistant_name=None, source_id=None, source_name=None,
            detail=None, client_ip=None, request_id=None,
        )
        self.assertIsNone(item.assistant_name)

    # ------------------------------------------------------------ conversa

    def test_pergunta_usa_so_as_fontes_do_assistente_e_marca_citados(self):
        resultado = self._perguntar(self.ana)
        self.assertEqual(len(self.buscas), 1)
        self.assertEqual(self.buscas[0][0], SHA)
        self.assertEqual(self.buscas[0][2], {"pasta": "x"})
        # Versão antiga (sem capacidades gravadas) = só a função buscar.
        self.assertEqual(self.buscas[0][3:], ("buscar", ["buscar"]))
        enviado = self.respostas[0]
        self.assertEqual(enviado["api_key"], "sk-ant-teste-123")
        self.assertEqual(enviado["template"]["pedido"]["caminho"], "/messages")
        self.assertEqual(enviado["base_url"], "https://api.anthropic.com/v1")
        self.assertEqual([t.name for t in enviado["tools"]], [f"s{self.fonte.id}_buscar"])
        self.assertIn("Pasta RH", enviado["tools"][0].description)

        mensagem = resultado["message"]
        self.assertEqual(mensagem["content"], "São 30 dias de férias.")
        # um arquivo por referência, só os citados aparecem
        self.assertEqual([f["name"] for f in mensagem["files"]], ["Politicas/ferias.pdf"])
        self.assertEqual(self.db.query(BaboonMessageReference).count(), 2)
        AskResult(**resultado)

    def test_historico_vai_para_a_proxima_pergunta(self):
        primeira = self._perguntar(self.ana)
        self._perguntar(self.ana, primeira["conversation"]["id"], "E se eu vender 10 dias?")
        historico = self.respostas[1]["history"]
        self.assertEqual(historico[0], ("user", "Quantos dias de férias?"))
        self.assertEqual(historico[1], ("assistant", "São 30 dias de férias."))

    def test_conversa_de_outra_pessoa_e_invisivel(self):
        self._grant_extra(self.bruno, self.rh)
        conversa = self._perguntar(self.ana)["conversation"]["id"]
        self.assertEqual(self._status(lambda: service.obter_conversa(self.db, self.bruno, conversa)), 404)
        self.assertEqual(self._status(lambda: self._perguntar(self.bruno, conversa)), 404)

    def _grant_extra(self, user, role):
        self.db.add(UserRole(user_id=user.id, role_id=role.id))
        self.db.commit()

    def test_fonte_com_erro_vira_aviso(self):
        def falha(*args, **kwargs):
            raise sources.SourceError("tempo_esgotado")

        with mock.patch.object(service.sources, "executar_ferramenta", falha):
            resultado = self._perguntar(self.ana)
        self.assertEqual(len(resultado["message"]["notices"]), 1)
        self.assertIn("Pasta RH", resultado["message"]["notices"][0])

    def test_erro_do_provedor_sem_detalhe_bruto(self):
        def falha(**kwargs):
            raise ai_provider.ProviderError("chave_invalida")

        with mock.patch.object(service.ai_provider, "responder", falha):
            with self.assertRaises(service.AssistantServiceError) as contexto:
                self._perguntar(self.ana)
        self.assertEqual(contexto.exception.status_code, 502)
        self.assertEqual(contexto.exception.message, service.PROVIDER_ERROR_MESSAGES["chave_invalida"])
        self.assertEqual(self.db.query(BaboonConversation).count(), 0)

    def test_limite_por_minuto(self):
        with mock.patch.dict(os.environ, {"SAVANNAZ_ASSISTANTS_QUESTIONS_PER_MINUTE": "2"}):
            self._perguntar(self.ana)
            self._perguntar(self.ana)
            self.assertEqual(self._status(lambda: self._perguntar(self.ana)), 429)

    def test_pergunta_vazia_ou_grande(self):
        self.assertEqual(self._status(lambda: self._perguntar(self.ana, pergunta="   ")), 422)
        self.assertEqual(self._status(lambda: self._perguntar(self.ana, pergunta="x" * 4001)), 422)

    # ------------------------------------------------------------ download

    def _referencias(self):
        self._perguntar(self.ana)
        return {r.reference: r.id for r in self.db.query(BaboonMessageReference).all()}

    def test_download_da_referencia_citada(self):
        referencias = self._referencias()
        nome, conteudo = service.baixar_referencia(self.db, self.ana, referencias["ref-ferias"])
        self.assertEqual((nome, conteudo), ("ferias.pdf", b"%PDF-teste"))
        self.assertEqual(self.downloads, ["ref-ferias"])

    def test_download_de_outra_pessoa_negado(self):
        referencias = self._referencias()
        self._grant_extra(self.bruno, self.rh)
        self.assertEqual(
            self._status(lambda: service.baixar_referencia(self.db, self.bruno, referencias["ref-ferias"])), 404
        )
        self.assertEqual(self.downloads, [])

    def test_download_negado_sem_papel_ou_fonte_desligada(self):
        referencias = self._referencias()
        service.salvar_assistente(
            self.db, self.admin, assistant_id=self.assistente.id, name="Assistente RH", description=None,
            instructions="", provider_id=self.provedor.id, role_ids=[self.rh.id], source_ids=[],
        )
        self._republicar()
        self.assertEqual(
            self._status(lambda: service.baixar_referencia(self.db, self.ana, referencias["ref-ferias"])), 404
        )
        self.assertEqual(self._status(lambda: service.baixar_referencia(self.db, self.ana, 999)), 404)
        self.assertEqual(self.downloads, [])

    # ------------------------------------------------------------ segredos e contrato

    def test_chave_de_api_nunca_serializada(self):
        dados = service.serializar_provedor(self.provedor)
        self.assertTrue(dados["has_api_key"])
        self.assertNotIn("sk-ant-teste-123", repr(dados))
        self.assertNotIn("api_key_encrypted", dados)
        ProviderItem(**dados)
        self.assertNotIn("sk-ant-teste-123", self.provedor.api_key_encrypted)

    def test_editar_provedor_sem_chave_mantem_a_atual(self):
        service.salvar_provedor(
            self.db, self.admin, provider_id=self.provedor.id, name="Claude", kind="anthropic",
            model="claude-sonnet-5-5", api_key=None,
        )
        self.assertEqual(
            service._chave_do_provedor(self.db.get(BaboonAiProvider, self.provedor.id)), "sk-ant-teste-123"
        )

    def test_auditoria_nao_guarda_a_chave(self):
        self._perguntar(self.ana)
        textos = " ".join((e.detail or "") for e in self.db.query(BaboonAssistantAuditEvent).all())
        self.assertNotIn("sk-ant-teste-123", textos)
        eventos = {e.event for e in self.db.query(BaboonAssistantAuditEvent).all()}
        self.assertTrue({"provider.create", "assistant.create", "assistant.publish", "chat.ask"} <= eventos)

    def test_contrato_das_respostas(self):
        SourceItem(**service.serializar_fonte(self.db, self.fonte))
        AssistantAdminItem(**service.serializar_assistente_admin(self.db, self.assistente), can_edit=True)
        conversa = self._perguntar(self.ana)["conversation"]["id"]
        detalhe = ConversationDetail(**service.obter_conversa(self.db, self.ana, conversa))
        self.assertEqual([m.role for m in detalhe.messages], ["user", "assistant"])
        # nenhuma referência interna ou caminho no contrato da conversa
        self.assertNotIn("ref-ferias", detalhe.model_dump_json())

    def test_limpeza_de_conversas_antigas(self):
        conversa_id = self._perguntar(self.ana)["conversation"]["id"]
        conversa = self.db.get(BaboonConversation, conversa_id)
        conversa.updated_at = service._utcnow() - service.timedelta(days=service.retention_days() + 1)
        self.db.commit()
        self.assertEqual(service.limpar_conversas_antigas(self.db, forcar=True), 1)
        self.assertEqual(self.db.query(BaboonMessage).count(), 0)


    # ------------------------------------------------------------ pastas

    def _pasta(self, nome, pai=None, usuario=None):
        return service.salvar_pasta(self.db, usuario or self.admin, folder_id=None, name=nome, parent_id=pai)

    def test_pastas_em_arvore_e_caminho_no_assistente(self):
        rh = self._pasta("RH")
        ferias = self._pasta("Férias", rh.id)
        FolderItem(**service.serializar_pasta(ferias))
        service.salvar_assistente(
            self.db, self.admin, assistant_id=self.assistente.id, name="Assistente RH", description=None,
            instructions="", provider_id=self.provedor.id, role_ids=[self.rh.id], source_ids=[self.fonte.id],
            folder_id=ferias.id,
        )
        publico = service.serializar_assistente_publico(self.db, self.db.get(BaboonAssistant, self.assistente.id))
        self.assertEqual(publico["folder_path"], ["RH", "Férias"])
        self.assertEqual(publico["answered_by"], "lion_ai")
        AssistantPublicItem(**publico)
        # Não revela fontes, perfis nem provedor.
        self.assertNotIn("source_ids", publico)
        self.assertNotIn("provider_id", publico)

    def test_pasta_nome_repetido_no_mesmo_lugar(self):
        rh = self._pasta("RH")
        self._pasta("Férias", rh.id)
        self.assertEqual(self._status(lambda: self._pasta("férias", rh.id)), 409)
        # Em outro lugar pode.
        self._pasta("Férias")

    def test_pasta_nao_entra_nela_mesma(self):
        a = self._pasta("A")
        b = self._pasta("B", a.id)
        self.assertEqual(
            self._status(lambda: service.salvar_pasta(self.db, self.admin, folder_id=a.id, name="A", parent_id=b.id)),
            422,
        )
        self.assertEqual(
            self._status(lambda: service.salvar_pasta(self.db, self.admin, folder_id=a.id, name="A", parent_id=a.id)),
            422,
        )

    def test_pasta_profundidade_maxima(self):
        pai = None
        pastas = []
        for nivel in range(service.ASSISTANT_FOLDER_MAX_DEPTH):
            pasta = self._pasta(f"N{nivel}", pai)
            pastas.append(pasta)
            pai = pasta.id
        self.assertEqual(self._status(lambda: self._pasta("Funda demais", pai)), 422)
        # Mover uma subárvore para baixo também respeita o limite.
        outra = self._pasta("Outra")
        self._pasta("Filha", outra.id)
        self.assertEqual(
            self._status(
                lambda: service.salvar_pasta(
                    self.db, self.admin, folder_id=outra.id, name="Outra", parent_id=pastas[-2].id
                )
            ),
            422,
        )

    def test_excluir_so_pasta_vazia(self):
        rh = self._pasta("RH")
        filha = self._pasta("Filha", rh.id)
        self.assertEqual(self._status(lambda: service.excluir_pasta(self.db, self.admin, rh.id)), 409)
        service.salvar_assistente(
            self.db, self.admin, assistant_id=self.assistente.id, name="Assistente RH", description=None,
            instructions="", provider_id=self.provedor.id, role_ids=[self.rh.id], source_ids=[self.fonte.id],
            folder_id=filha.id,
        )
        self.assertEqual(self._status(lambda: service.excluir_pasta(self.db, self.admin, filha.id)), 409)
        service.salvar_assistente(
            self.db, self.admin, assistant_id=self.assistente.id, name="Assistente RH", description=None,
            instructions="", provider_id=self.provedor.id, role_ids=[self.rh.id], source_ids=[self.fonte.id],
            folder_id=None,
        )
        service.excluir_pasta(self.db, self.admin, filha.id)
        service.excluir_pasta(self.db, self.admin, rh.id)
        self.assertEqual(self.db.query(BaboonAssistantFolder).count(), 0)

    def test_assistente_com_pasta_inexistente(self):
        self.assertEqual(
            self._status(
                lambda: service.salvar_assistente(
                    self.db, self.admin, assistant_id=None, name="X", description=None, instructions="",
                    provider_id=None, role_ids=[], source_ids=[], folder_id=999,
                )
            ),
            422,
        )

    # ------------------------------------------------------------ provedor OpenAI

    def test_provedor_openai_local_sem_chave(self):
        local = service.salvar_provedor(
            self.db, self.admin, provider_id=None, name="Ollama", kind="openai_compatible",
            model="llama3.1", api_key=None, base_url="http://servidor-ia:11434/v1/",
        )
        dados = service.serializar_provedor(local)
        self.assertEqual(dados["base_url"], "http://servidor-ia:11434/v1")
        self.assertFalse(dados["runs_in_cloud"])
        self.assertFalse(dados["has_api_key"])
        ProviderItem(**dados)
        self.assertIsNone(service._chave_do_provedor(local))

    def test_provedor_openai_endereco_e_modelo_obrigatorios(self):
        for base_url in (None, "ftp://x", "http://user:senha@host/v1", "http://host/v1?x=1", "nao e url"):
            self.assertEqual(
                self._status(
                    lambda b=base_url: service.salvar_provedor(
                        self.db, self.admin, provider_id=None, name="X", kind="openai_compatible",
                        model="m", api_key=None, base_url=b,
                    )
                ),
                422,
                base_url,
            )
        self.assertEqual(
            self._status(
                lambda: service.salvar_provedor(
                    self.db, self.admin, provider_id=None, name="X", kind="openai_compatible",
                    model="", api_key=None, base_url="https://api.exemplo.com/v1",
                )
            ),
            422,
        )

    def test_provedor_na_nuvem(self):
        self.assertTrue(ai_provider.roda_na_nuvem(None))
        self.assertTrue(ai_provider.roda_na_nuvem("https://api.openai.com/v1"))
        for local in ("http://localhost:11434/v1", "http://127.0.0.1:1234/v1", "http://10.0.0.5/v1",
                      "http://ia.empresa.local/v1", "http://servidor/v1", "http://192.168.1.2:8000/v1"):
            self.assertFalse(ai_provider.roda_na_nuvem(local), local)

    # ------------------------------------------------------------ molde do provedor

    def test_pedido_antigo_sem_molde_recebe_o_molde_pronto(self):
        dados = service.serializar_provedor(self.provedor)
        self.assertEqual(dados["template"]["pedido"]["caminho"], "/messages")
        self.assertIn("anthropic-beta", dados["template"]["pedido"]["cabecalhos"])
        self.assertEqual(dados["base_url"], "https://api.anthropic.com/v1")
        self.assertEqual(dados["kind"], "anthropic")
        antigo = service.salvar_provedor(
            self.db, self.admin, provider_id=None, name="Claude antigo", kind="anthropic",
            model="claude-modelo-antigo", api_key=None,
        )
        self.assertNotIn("anthropic-beta", antigo.template["pedido"]["cabecalhos"])
        self.assertNotIn("fallbacks", antigo.template["pedido"]["corpo"])

    def test_molde_proprio_e_tipo_pelo_endereco(self):
        molde = provider_template.molde_pronto("openai")
        molde["pedido"]["corpo"]["max_completion_tokens"] = 4000
        del molde["pedido"]["corpo"]["max_tokens"]
        provedor = service.salvar_provedor(
            self.db, self.admin, provider_id=None, name="DeepSeek", model="deepseek-chat",
            api_key=None, base_url="https://api.deepseek.com/v1", template=molde,
        )
        dados = service.serializar_provedor(provedor)
        self.assertEqual(dados["kind"], "openai_compatible")
        self.assertEqual(dados["template"], molde)
        self.assertTrue(dados["runs_in_cloud"])
        ProviderItem(**dados)

        # Editar sem mandar molde mantém o molde salvo.
        service.salvar_provedor(
            self.db, self.admin, provider_id=provedor.id, name="DeepSeek", model="deepseek-chat",
            api_key=None, base_url="https://api.deepseek.com/v1",
        )
        self.assertEqual(self.db.get(BaboonAiProvider, provedor.id).template, molde)

    def test_molde_invalido_vira_422_sem_repetir_valores(self):
        molde = provider_template.molde_pronto("openai")
        molde["pedido"]["cabecalhos"]["Authorization"] = "Bearer sk-colado-no-molde"
        with self.assertRaises(service.AssistantServiceError) as contexto:
            service.salvar_provedor(
                self.db, self.admin, provider_id=None, name="X", model="m", api_key=None,
                base_url="https://api.exemplo.com/v1", template=molde,
            )
        self.assertEqual(contexto.exception.status_code, 422)
        self.assertTrue(contexto.exception.message.startswith("Molde inválido:"))
        self.assertNotIn("sk-colado-no-molde", contexto.exception.message)
        self.assertEqual(self._status(lambda: service.salvar_provedor(
            self.db, self.admin, provider_id=None, name="X", model="m", api_key=None,
            base_url="https://api.exemplo.com/v1",
        )), 422)

    def test_claude_sem_chave_vai_sem_cabecalho_de_chave(self):
        provedor = service.salvar_provedor(
            self.db, self.admin, provider_id=None, name="Sem chave", kind="anthropic", model=None, api_key=None,
        )
        self.assertIsNone(service._chave_do_provedor(provedor))

    def test_erro_do_molde_diz_o_caminho(self):
        erro = ai_provider.ProviderError("molde_sem_pedido", "choices[0].message.tool_calls")
        self.assertIn("choices[0].message.tool_calls", service.mensagem_do_provedor(erro))
        self.assertNotIn("{detalhe}", service.mensagem_do_provedor(ai_provider.ProviderError("molde_sem_texto")))
        for preset in service.moldes_prontos():
            provider_template.validar_molde(preset["template"])

    # ------------------------------------------------------------ configurações e limites

    def _salvar_config(self, confirmation=None, **mudancas):
        dados = service.obter_configuracoes(self.db)
        campos = {k: dados[k] for k in service.CAMPOS_DA_CONFIGURACAO}
        campos.update(mudancas)
        return service.salvar_configuracoes(self.db, self.admin, confirmation=confirmation, **campos)

    def _eventos(self, evento):
        return self.db.query(BaboonAssistantAuditEvent).filter(BaboonAssistantAuditEvent.event == evento).count()

    def test_configuracao_padrao_e_os_valores_de_antes(self):
        with mock.patch.dict(os.environ, {}, clear=True):
            dados = service.obter_configuracoes(self.db)
        AssistantSettings(**dados)
        self.assertEqual(
            [dados[k] for k in service.CAMPOS_DA_CONFIGURACAO],
            [5, 120, 150, 5, 10, 50, 1800, 50, 20, 150, 60],
        )
        self._perguntar(self.ana)
        self.assertEqual(self.respostas[-1]["limites"], ai_provider.Limites())

    def test_limites_da_configuracao_chegam_na_pergunta(self):
        self._salvar_config(
            max_tool_calls=3, call_timeout_seconds=60, answer_deadline_seconds=90, max_response_mb=2,
        )
        self.assertEqual(self._eventos("settings.update"), 1)
        self._perguntar(self.ana)
        self.assertEqual(
            self.respostas[-1]["limites"],
            ai_provider.Limites(
                max_tool_calls=3, call_timeout_seconds=60, answer_deadline_seconds=90,
                max_response_bytes=2 * 1024 * 1024,
            ),
        )

    def test_limite_acima_do_teto_ou_invalido(self):
        for mudanca in (
            {"max_tool_calls": 51},
            {"answer_deadline_seconds": 1801},
            {"max_response_mb": 51},
            {"max_tool_calls": 0},
            {"call_timeout_seconds": 200, "answer_deadline_seconds": 150},
            {"questions_per_minute": 601},
            {"source_tool_timeout_seconds": 4},
            {"source_answer_timeout_seconds": 86401},
            {"source_download_timeout_seconds": 0},
        ):
            self.assertEqual(self._status(lambda: self._salvar_config(**mudanca)), 422, mudanca)

    def test_tempos_das_fontes_vem_da_configuracao(self):
        self._salvar_config(
            source_tool_timeout_seconds=45, source_answer_timeout_seconds=400,
            source_download_timeout_seconds=90,
        )
        referencias = self._referencias()
        service.baixar_referencia(self.db, self.ana, referencias["ref-ferias"])
        self.assertEqual(self.tempos_das_fontes, [("ferramenta", 45), ("baixar", 90)])
        pronta = service._preparar_execucao(self.db, self.fonte)
        self.assertEqual(pronta.tempos, {"ferramenta": 45, "responder": 400, "baixar": 90})

    def test_cliente_antigo_sem_tempos_das_fontes_mantem_os_valores(self):
        self._salvar_config(source_answer_timeout_seconds=400)
        dados = service.obter_configuracoes(self.db)
        campos = {k: dados[k] for k in service.CAMPOS_DA_CONFIGURACAO if not k.startswith("source_")}
        salvo = service.salvar_configuracoes(self.db, self.admin, **campos)
        self.assertEqual(salvo["source_answer_timeout_seconds"], 400)
        AssistantSettingsSave(**campos)

    def test_tetos_exigem_confirmacao_digitada(self):
        self.assertEqual(self._status(lambda: self._salvar_config(ceiling_tool_calls=80)), 422)
        self.assertEqual(self._status(lambda: self._salvar_config("alterar", ceiling_tool_calls=80)), 422)
        dados = self._salvar_config(service.CONFIRMACAO_TETOS, ceiling_tool_calls=80, max_tool_calls=70)
        self.assertEqual((dados["ceiling_tool_calls"], dados["max_tool_calls"]), (80, 70))
        self.assertEqual(self._eventos("settings.ceilings"), 1)
        # Valor absurdo continua recusado, mesmo confirmado.
        self.assertEqual(
            self._status(lambda: self._salvar_config(service.CONFIRMACAO_TETOS, ceiling_tool_calls=100000)), 422
        )

    def test_perguntas_por_minuto_vem_da_configuracao(self):
        self._salvar_config(questions_per_minute=2)
        self._perguntar(self.ana)
        self._perguntar(self.ana)
        self.assertEqual(self._status(lambda: self._perguntar(self.ana)), 429)

    def _assistente_com(self, usuario=None, **limites):
        assistente = service.salvar_assistente(
            self.db, usuario or self.admin, assistant_id=self.assistente.id, name="Assistente RH",
            description=None, instructions="", provider_id=self.provedor.id,
            role_ids=[self.rh.id], source_ids=[self.fonte.id], **limites,
        )
        # Quem conversa usa a versão publicada: publica a mudança.
        return self._republicar() or assistente

    def _republicar(self):
        service.publicar_assistente(self.db, self.admin, self.assistente.id, True)

    def test_excecao_do_assistente(self):
        assistente = self._assistente_com(max_tool_calls=8, answer_deadline_seconds=300)
        dados = service.serializar_assistente_admin(self.db, assistente)
        self.assertEqual((dados["max_tool_calls"], dados["answer_deadline_seconds"]), (8, 300))
        self.assertEqual(
            (dados["effective_max_tool_calls"], dados["effective_answer_deadline_seconds"]), (8, 300)
        )
        publico = service.serializar_assistente_publico(self.db, assistente)
        self.assertEqual(publico["answer_deadline_seconds"], 300)
        self._perguntar(self.ana)
        limites = self.respostas[-1]["limites"]
        self.assertEqual((limites.max_tool_calls, limites.answer_deadline_seconds), (8, 300))

        self.assertEqual(self._status(lambda: self._assistente_com(max_tool_calls=51)), 422)
        self.assertEqual(self._status(lambda: self._assistente_com(answer_deadline_seconds=5)), 422)

        # Teto baixado depois: vale o teto.
        self._salvar_config(service.CONFIRMACAO_TETOS, ceiling_tool_calls=6, max_tool_calls=5)
        self._perguntar(self.ana)
        self.assertEqual(self.respostas[-1]["limites"].max_tool_calls, 6)

        # Vazio volta a usar a configuração.
        self._assistente_com()
        self._perguntar(self.ana)
        self.assertEqual(self.respostas[-1]["limites"].max_tool_calls, 5)

    def test_chave_no_endereco_exige_confirmacao(self):
        molde = provider_template.molde_pronto("openai")
        molde["pedido"]["caminho"] = "/chat/completions?key={chave}"
        molde["pedido"]["cabecalhos"] = {}

        def salvar(provider_id=None, **extra):
            return service.salvar_provedor(
                self.db, self.admin, provider_id=provider_id, name="Chave no link", model="m",
                api_key="k-falsa", base_url="https://ia.exemplo/v1", template=molde, **extra,
            )

        self.assertEqual(self._status(lambda: salvar()), 422)
        self.assertEqual(self._status(lambda: salvar(key_in_url=True)), 422)
        self.assertEqual(self._status(lambda: salvar(key_in_url=True, confirmation="sim")), 422)
        provedor = salvar(key_in_url=True, confirmation=service.CONFIRMACAO_CHAVE_NO_ENDERECO)
        dados = service.serializar_provedor(provedor)
        self.assertTrue(dados["key_in_url"])
        ProviderItem(**dados)
        self.assertEqual(self._eventos("provider.key_in_url"), 1)
        # Já liberada: editar não pede de novo.
        salvar(provider_id=provedor.id, key_in_url=True)
        self.assertEqual(self._eventos("provider.key_in_url"), 1)
        # Desligar com o molde ainda usando a chave no caminho: recusado.
        self.assertEqual(self._status(lambda: salvar(provider_id=provedor.id, key_in_url=False)), 422)

    def test_interrogacao_com_valor_fixo_no_caminho(self):
        molde = provider_template.molde_pronto("openai")
        molde["pedido"]["caminho"] = "/openai/deployments/gpt/chat/completions?api-version=2024-10-21"
        molde["pedido"]["cabecalhos"] = {"api-key": "{chave}"}
        provedor = service.salvar_provedor(
            self.db, self.admin, provider_id=None, name="Azure antigo", model="gpt",
            api_key="k-falsa", base_url="https://recurso.openai.azure.com", template=molde,
        )
        self.assertFalse(service.serializar_provedor(provedor)["key_in_url"])

    # ------------------------------------------------------------ várias fontes

    def _fonte(self, nome, capacidades=None, sha="b" * 64):
        fonte = service.salvar_fonte(
            self.db, self.admin, source_id=None, name=nome, description=None, config={}, vault_credential_id=None,
        )
        self.db.add(
            BaboonSourceVersion(
                source_id=fonte.id, version_number=1, sha256=sha, size_bytes=10,
                original_filename="f.zip", published_by_user_id=self.admin.id, published_at=service._utcnow(),
                capabilities_json=json.dumps(capacidades) if capacidades else None,
            )
        )
        self.db.commit()
        return fonte

    def test_ferramentas_de_varias_fontes_tem_nomes_unicos(self):
        outra = self._fonte(
            "Pasta TI",
            {"tools": [{"name": "buscar", "description": "TI"}, {"name": "listar", "description": ""}],
             "responder": False, "baixar": False},
        )
        service.salvar_assistente(
            self.db, self.admin, assistant_id=self.assistente.id, name="Assistente RH", description=None,
            instructions="", provider_id=self.provedor.id, role_ids=[self.rh.id],
            source_ids=[self.fonte.id, outra.id],
        )
        self._republicar()
        self._perguntar(self.ana)
        nomes = [t.name for t in self.respostas[0]["tools"]]
        self.assertEqual(len(nomes), len(set(nomes)))
        self.assertEqual(
            sorted(nomes), sorted([f"s{self.fonte.id}_buscar", f"s{outra.id}_buscar", f"s{outra.id}_listar"])
        )

    def test_download_negado_se_versao_nao_tem_baixar(self):
        referencias = self._referencias()
        self.db.add(
            BaboonSourceVersion(
                source_id=self.fonte.id, version_number=2, sha256="c" * 64, size_bytes=10,
                original_filename="v2.zip", published_by_user_id=self.admin.id, published_at=service._utcnow(),
                capabilities_json=json.dumps(
                    {"tools": [{"name": "buscar", "description": ""}], "responder": False, "baixar": False}
                ),
            )
        )
        self.db.commit()
        self._republicar()
        self.assertEqual(
            self._status(lambda: service.baixar_referencia(self.db, self.ana, referencias["ref-ferias"])), 502
        )
        self.assertEqual(self.downloads, [])

    def test_resposta_cortada_vira_aviso(self):
        def cortada(**kwargs):
            return ai_provider.Answer(text="Parte da resposta", model="m", truncated=True)

        with mock.patch.object(service.ai_provider, "responder", cortada):
            resultado = self._perguntar(self.ana)
        self.assertIn("A resposta foi cortada por ser longa demais.", resultado["message"]["notices"])

    # ------------------------------------------------------------ modo responder

    RESPONDER = {"tools": [], "responder": True, "baixar": True}

    def _assistente_responder(self, fonte, provider_id=None):
        assistente = service.salvar_assistente(
            self.db, self.admin, assistant_id=None, name="Agente pronto", description=None, instructions="",
            provider_id=provider_id, role_ids=[self.rh.id], source_ids=[fonte.id], ai_device_ids=[MAQUINA],
        )
        service.publicar_assistente(self.db, self.admin, assistente.id, True)
        return assistente

    def test_sem_maquina_de_ia_responde_com_mensagem_do_lion(self):
        fonte = self._fonte("Agente", self.RESPONDER, sha="d" * 64)
        assistente = self._assistente_responder(fonte)
        with mock.patch.object(service.source_remote, "listar_devices_ia", lambda db: []):
            with self.assertRaises(service.AssistantServiceError) as erro:
                service.enviar_pergunta(
                    self.db, self.ana, assistant_id=assistente.id, conversation_id=None, question="Oi?",
                )
        self.assertEqual(erro.exception.status_code, 502)
        self.assertIn("Nenhuma máquina de IA disponível", str(erro.exception))

    def test_tela_espera_o_prazo_da_fonte_que_responde_sozinha(self):
        # Os limites valem só para a IA do Lion; um tempo total baixo
        # não pode cortar a espera de uma fonte que responde sozinha.
        self._salvar_config(answer_deadline_seconds=30, call_timeout_seconds=20)
        fonte = self._fonte("Agente", self.RESPONDER, sha="d" * 64)
        assistente = self._assistente_responder(fonte)
        publico = service.serializar_assistente_publico(self.db, assistente)
        self.assertEqual(publico["answer_deadline_seconds"], sources.RESPONDER_TIMEOUT_SECONDS)
        self.assertEqual(service.serializar_assistente_publico(self.db, self.assistente)["answer_deadline_seconds"], 30)

    def test_codigo_desconhecido_da_maquina_vira_mensagem_generica(self):
        fonte = self._fonte("Agente", self.RESPONDER, sha="d" * 64)
        assistente = self._assistente_responder(fonte)

        def falha(*args, **kwargs):
            raise sources.SourceError("codigo_novo")

        with mock.patch.object(service.sources, "responder", falha):
            with self.assertRaises(service.AssistantServiceError) as erro:
                service.enviar_pergunta(
                    self.db, self.ana, assistant_id=assistente.id, conversation_id=None, question="Oi?",
                )
        self.assertEqual(erro.exception.status_code, 502)
        self.assertNotIn("codigo_novo", str(erro.exception))

    def test_pergunta_usa_um_executor_remoto_para_todas_as_fontes(self):
        outra = self._fonte(
            "Pasta TI", {"tools": [{"name": "listar", "description": ""}], "responder": False, "baixar": False},
        )
        service.salvar_assistente(
            self.db, self.admin, assistant_id=self.assistente.id, name="Assistente RH", description=None,
            instructions="", provider_id=self.provedor.id, role_ids=[self.rh.id],
            source_ids=[self.fonte.id, outra.id],
        )
        self._republicar()
        executores = []
        original = service._preparar_execucao

        def espiar(db, fonte, executor=None, *versao):
            executores.append(executor)
            return original(db, fonte, executor, *versao)

        with mock.patch.object(service, "_preparar_execucao", espiar):
            self._perguntar(self.ana)
        self.assertEqual(len(executores), 2)
        self.assertIsInstance(executores[0], service.source_remote.ExecutorRemoto)
        self.assertIs(executores[0], executores[1])

    def test_responder_publica_sem_provedor_e_nao_chama_a_ia_do_lion(self):
        fonte = self._fonte("Agente", self.RESPONDER, sha="d" * 64)
        assistente = self._assistente_responder(fonte)
        self.assertEqual(service.serializar_assistente_admin(self.db, assistente)["mode"], "responder")
        chamadas = []

        self._salvar_config(source_answer_timeout_seconds=400)

        def fake_responder_fonte(sha, pergunta, historico, config, credencial, timeout=150, executor=None):
            chamadas.append((sha, pergunta, historico))
            self.assertEqual(timeout, 400)
            return sources.ResponderOutput(texto="Resposta do código.", arquivos=[("manual.pdf", "rh/manual.pdf")])

        with mock.patch.object(service.sources, "responder", fake_responder_fonte):
            primeira = service.enviar_pergunta(
                self.db, self.ana, assistant_id=assistente.id, conversation_id=None, question="Oi?",
            )
            service.enviar_pergunta(
                self.db, self.ana, assistant_id=assistente.id,
                conversation_id=primeira["conversation"]["id"], question="E agora?",
            )
        self.assertEqual(self.respostas, [])
        self.assertEqual(primeira["message"]["content"], "Resposta do código.")
        self.assertEqual([f["name"] for f in primeira["message"]["files"]], ["manual.pdf"])
        self.assertEqual(chamadas[0][0], "d" * 64)
        self.assertEqual(
            chamadas[1][2],
            [{"papel": "usuario", "texto": "Oi?"}, {"papel": "assistente", "texto": "Resposta do código."}],
        )
        publico = service.serializar_assistente_publico(self.db, assistente)
        self.assertEqual(publico["answered_by"], "source_code")
        AskResult(**primeira)

        referencia = self.db.query(BaboonMessageReference).filter_by(reference="rh/manual.pdf").first()
        self.assertTrue(referencia.cited)
        self.assertEqual(service.baixar_referencia(self.db, self.ana, referencia.id), ("ferias.pdf", b"%PDF-teste"))

    def test_responder_erro_sem_mensagem_bruta(self):
        fonte = self._fonte("Agente", self.RESPONDER, sha="d" * 64)
        assistente = self._assistente_responder(fonte)

        def falha(*args, **kwargs):
            raise sources.SourceError("execucao", "RuntimeError em fonte.py:3")

        with mock.patch.object(service.sources, "responder", falha):
            with self.assertRaises(service.AssistantServiceError) as contexto:
                service.enviar_pergunta(
                    self.db, self.ana, assistant_id=assistente.id, conversation_id=None, question="Oi?",
                )
        self.assertEqual(contexto.exception.status_code, 502)
        self.assertNotIn("fonte.py", contexto.exception.message)
        self.assertEqual(self.db.query(BaboonConversation).count(), 0)

    def test_fonte_responder_fica_sozinha_no_assistente(self):
        fonte = self._fonte("Agente", self.RESPONDER, sha="d" * 64)
        self.assertEqual(
            self._status(
                lambda: service.salvar_assistente(
                    self.db, self.admin, assistant_id=None, name="Misturado", description=None, instructions="",
                    provider_id=self.provedor.id, role_ids=[], source_ids=[self.fonte.id, fonte.id],
                )
            ),
            422,
        )

    def test_publicar_versao_responder_bloqueada_se_fonte_esta_com_outras(self):
        outra = self._fonte("Pasta TI")
        service.salvar_assistente(
            self.db, self.admin, assistant_id=self.assistente.id, name="Assistente RH", description=None,
            instructions="", provider_id=self.provedor.id, role_ids=[self.rh.id],
            source_ids=[self.fonte.id, outra.id],
        )
        buffer = io.BytesIO()
        with zipfile.ZipFile(buffer, "w") as arquivo_zip:
            arquivo_zip.writestr("fonte.py", "def responder(pergunta):\n    return 'oi'\n")
        pasta = tempfile.mkdtemp(prefix="savannaz-fontes-")
        try:
            with mock.patch.dict(os.environ, {"SAVANNAZ_ASSISTANTS_STORAGE_DIR": pasta}):
                status = self._status(
                    lambda: service.publicar_versao(
                        self.db, self.admin, source_id=self.fonte.id, filename="r.zip",
                        content=buffer.getvalue(), notes=None,
                    )
                )
                self.assertEqual(status, 422)
                # Numa fonte sem outros vínculos, publica e mostra o modo.
                solo = self._fonte("Solo")
                versao = service.publicar_versao(
                    self.db, self.admin, source_id=solo.id, filename="r.zip", content=buffer.getvalue(), notes=None,
                )
        finally:
            shutil.rmtree(pasta, ignore_errors=True)
        self.assertEqual(service.serializar_versao(versao)["mode"], "responder")

    def test_serializar_versao_mostra_modo_e_funcoes(self):
        versao = self.db.query(BaboonSourceVersion).filter_by(source_id=self.fonte.id).first()
        dados = service.serializar_versao(versao)
        self.assertEqual(dados["mode"], "tools")
        self.assertEqual([t["name"] for t in dados["tools"]], ["buscar"])
        self.assertTrue(dados["can_download"])
        SourceVersionItem(**dados)


    # ------------------------------------------------------------ filtro de conteúdo

    # CPF falso, montado pelo dígito verificador (não é de ninguém).
    @staticmethod
    def _cpf_falso(base="123456789"):
        def digito(numeros):
            soma = sum(int(n) * peso for n, peso in zip(numeros, range(len(numeros) + 1, 1, -1)))
            resto = soma * 10 % 11
            return "0" if resto == 10 else str(resto)

        primeiro = digito(base)
        return base + primeiro + digito(base + primeiro)

    def _filtro_da_empresa(self, **filtro):
        dados = service.obter_configuracoes(self.db)
        campos = {k: dados[k] for k in service.TODOS_OS_CAMPOS}
        campos["content_filter"] = {"blocked_terms": [], "mask": [], **filtro}
        return service.salvar_configuracoes(self.db, self.admin, **campos)

    def _filtro_do_agente(self, publicar=True, **filtro):
        atual = self.assistente
        service.salvar_assistente(
            self.db, self.admin, assistant_id=atual.id, name=atual.name, description=atual.description,
            instructions=atual.instructions, provider_id=atual.provider_id, role_ids=[self.rh.id],
            source_ids=[self.fonte.id],
            content_filter={"blocked_terms": [], "mask": [], "topic_terms": [], **filtro},
        )
        if publicar:
            service.publicar_assistente(self.db, self.admin, atual.id, True)

    def _detalhes(self, evento):
        return [
            e.detail or "" for e in self.db.query(BaboonAssistantAuditEvent).filter(
                BaboonAssistantAuditEvent.event == evento
            )
        ]

    def test_filtro_padrao_vazio_e_valida_o_que_salva(self):
        self.assertEqual(service.obter_configuracoes(self.db)["content_filter"], {"blocked_terms": [], "mask": []})
        salvo = self._filtro_da_empresa(blocked_terms=["  Salário ", "salario"], mask=["email", "cpf", "email"])
        self.assertEqual(salvo["content_filter"], {"blocked_terms": ["Salário"], "mask": ["cpf", "email"]})
        AssistantSettings(**salvo)
        self.assertEqual(self._status(lambda: self._filtro_da_empresa(mask=["rg"])), 422)
        # Cliente antigo sem o campo mantém o filtro salvo.
        dados = service.obter_configuracoes(self.db)
        campos = {k: dados[k] for k in service.CAMPOS_DA_CONFIGURACAO}
        salvo = service.salvar_configuracoes(self.db, self.admin, **campos)
        self.assertEqual(salvo["content_filter"]["blocked_terms"], ["Salário"])

    def test_termo_bloqueado_da_empresa_recusa_sem_chamar_a_ia(self):
        self._filtro_da_empresa(blocked_terms=["projeto aurora"])
        resposta = self._perguntar(self.ana, pergunta="Qual o prazo do Projeto Aurora?")
        self.assertEqual(resposta["message"]["content"], service.RECUSA_DO_FILTRO)
        self.assertEqual(self.respostas, [])
        detalhes = " ".join(self._detalhes("chat.filter"))
        self.assertIn("filtro=termo_bloqueado", detalhes)
        self.assertNotIn("aurora", detalhes.lower())

    def test_cpf_fica_escondido_na_pergunta_na_ia_e_na_resposta(self):
        self._filtro_da_empresa(mask=["cpf"])
        cpf = self._cpf_falso()
        original = service.ai_provider.responder

        def com_cpf(**kwargs):
            resposta = original(**kwargs)
            resposta.text = f"O CPF {cpf} tem 30 dias."
            return resposta

        with mock.patch.object(service.ai_provider, "responder", com_cpf):
            resposta = self._perguntar(self.ana, pergunta=f"Férias do CPF {cpf}?")
        self.assertNotIn(cpf, self.respostas[0]["question"])
        self.assertIn("[CPF oculto]", self.respostas[0]["question"])
        self.assertEqual(resposta["message"]["content"], "O CPF [CPF oculto] tem 30 dias.")
        guardadas = [m.content for m in self.db.query(BaboonMessage).all()]
        self.assertFalse(any(cpf in texto for texto in guardadas))
        self.assertNotIn(cpf, " ".join(self._detalhes("chat.filter")))

    def test_resposta_com_termo_bloqueado_vira_recusa(self):
        self._filtro_da_empresa(blocked_terms=["confidencial"])
        original = service.ai_provider.responder

        def vaza(**kwargs):
            resposta = original(**kwargs)
            resposta.text = "Isto é confidencial: 30 dias."
            return resposta

        with mock.patch.object(service.ai_provider, "responder", vaza):
            resposta = self._perguntar(self.ana)
        self.assertEqual(resposta["message"]["content"], service.RECUSA_DO_FILTRO)
        self.assertFalse(any("confidencial" in m.content for m in self.db.query(BaboonMessage).all()))

    def test_agente_soma_regras_e_nao_desliga_as_da_empresa(self):
        self._filtro_da_empresa(blocked_terms=["projeto aurora"])
        self._filtro_do_agente(blocked_terms=["bônus"])
        self.assertEqual(
            self._perguntar(self.ana, pergunta="E o bonus?")["message"]["content"], service.RECUSA_DO_FILTRO
        )
        self.assertEqual(
            self._perguntar(self.ana, pergunta="E o projeto aurora?")["message"]["content"],
            service.RECUSA_DO_FILTRO,
        )
        self.assertEqual(self.respostas, [])

    def test_tema_do_agente_recusa_pergunta_fora_dele(self):
        self._filtro_do_agente(topic_terms=["férias", "benefícios"])
        self.assertEqual(
            self._perguntar(self.ana, pergunta="Qual a capital da França?")["message"]["content"],
            service.RECUSA_DO_FILTRO,
        )
        self.assertEqual(self.respostas, [])
        self.assertIn("filtro=fora_do_tema", " ".join(self._detalhes("chat.filter")))
        self.assertEqual(self._perguntar(self.ana)["message"]["content"], "São 30 dias de férias.")

    def test_filtro_do_agente_so_vale_depois_de_publicar(self):
        self._filtro_do_agente(publicar=False, blocked_terms=["férias"])
        self.assertEqual(self._perguntar(self.ana)["message"]["content"], "São 30 dias de férias.")
        rascunho = service.enviar_pergunta(
            self.db, self.admin, assistant_id=self.assistente.id, conversation_id=None,
            question="Quantos dias de férias?", draft=True,
        )
        self.assertEqual(rascunho["message"]["content"], service.RECUSA_DO_FILTRO)
        service.publicar_assistente(self.db, self.admin, self.assistente.id, True)
        self.assertEqual(self._perguntar(self.ana)["message"]["content"], service.RECUSA_DO_FILTRO)

    def test_filtro_do_agente_valida_e_exige_gerenciar(self):
        self.assertEqual(self._status(lambda: self._filtro_do_agente(mask=["rg"])), 422)
        criado = service.salvar_assistente(
            self.db, self.carla, assistant_id=None, name="Da Carla", description=None, instructions="",
            provider_id=None, role_ids=[], source_ids=[],
        )
        self.assertEqual(
            self._status(lambda: service.salvar_assistente(
                self.db, self.carla, assistant_id=criado.id, name="Da Carla", description=None,
                instructions="", provider_id=None, role_ids=[], source_ids=[],
                content_filter={"blocked_terms": ["x"]},
            )),
            403,
        )
        self._filtro_do_agente(publicar=False, blocked_terms=["Bônus", "bonus"], mask=["email"])
        self.db.refresh(self.assistente)
        item = service.serializar_assistente_admin(self.db, self.assistente)
        self.assertEqual(
            item["content_filter"], {"blocked_terms": ["Bônus"], "mask": ["email"], "topic_terms": []}
        )
        AssistantAdminItem(**item, can_edit=True)
        self.assertTrue(self._detalhes("assistant.content_filter"))


if __name__ == "__main__":
    unittest.main()
