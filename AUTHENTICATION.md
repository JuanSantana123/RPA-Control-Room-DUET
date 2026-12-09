# Autenticação — SAVANNAZ Lion

## 1. Objetivo

O SAVANNAZ Lion utiliza autenticação para controlar o acesso à interface
web e às APIs do sistema.

A arquitetura de autenticação será dividida em dois cenários:

1. Usuários acessando a interface web.
2. Sistemas externos consumindo as APIs.

Cada cenário possui um mecanismo de autenticação próprio.

---

# 2. Autenticação da Interface Web

A interface web usa uma sessão gerenciada pelo SAVANNAZ Lion. No primeiro
acesso com senha temporária, defina uma nova senha e ative a autenticação em
dois fatores (2FA) antes de entrar no Control Room. A nova senha deve ter
pelo menos 12 caracteres, maiúscula, minúscula, número e símbolo, com até
72 bytes em UTF-8.

O fluxo abaixo resume a criação da sessão. Quando a conta exige troca de
senha, configuração de 2FA ou verificação do segundo fator, o Lion conclui
essas etapas antes de emitir a sessão.

```text
Usuário
   │
   │ username + senha
   ▼
Frontend React
   │
   │ POST /auth/login
   ▼
FastAPI
   │
   ├── Localiza usuário
   ├── Verifica senha
   ├── Cria sessão
   │
   ▼
Banco de dados
   │
   │ session_id
   ▼
FastAPI
   │
   │ Cookie HttpOnly
   ▼
Navegador