# SAVANNAZ — diretrizes de marca

## Arquitetura da família

| Marca | Papel no produto | Identidade |
|---|---|---|
| SAVANNAZ | ecossistema e marca-mãe | horizonte e circuito dourado |
| SAVANNAZ Lion | Control Room e orquestração | leão dourado |
| SAVANNAZ Cheetah | Runner e execução | guepardo laranja |
| SAVANNAZ Weaver | Studio e construção | pássaro e trama ciano |
| SAVANNAZ Rhino | Vault e credenciais | rinoceronte azul |
| SAVANNAZ Meerkat | observabilidade | suricato verde |
| SAVANNAZ Elephant | conhecimento reutilizável | elefante ametista |

Os nomes completos aparecem em instaladores, onboarding e contexto de produto. A navegação usa o nome funcional quando o contexto já está claro.

## Arquivos oficiais

Os PNGs fornecidos pela marca são a fonte visual oficial. Eles foram preservados sem redesenho em `frontend/public/brand/products/`:

- `*-signature.png`: assinatura integral, com símbolo, nome e função;
- `*-mark.png`: derivado compacto e transparente para cabeçalhos, favicon, instaladores e pequenos contextos;
- `frontend/public/brand/*.svg`: shims de compatibilidade que apontam para os PNGs oficiais.

O processo determinístico para copiar os originais e gerar os recortes compactos está em `tools/prepare-brand-assets.ps1`. Os arquivos do diretório de origem permanecem intactos.

## Aplicação

- Use a assinatura integral somente quando houver espaço suficiente para o nome permanecer legível.
- Use a marca compacta em cabeçalhos, sidebar, favicon, executáveis e controles menores.
- Preserve a proporção e a transparência; não recolora, distorce, inclina ou reconstrói os símbolos.
- Não aplique brilho ou sombra colorida adicional. A única sombra permitida é neutra e discreta para separar a imagem do fundo.
- O contexto de Bibliotecas e Modelos pertence ao Elephant; Desenvolvimento e Construção pertencem ao Weaver.
- Lion e Cheetah usam suas próprias marcas nos instaladores, desinstaladores e ícones de executável.

## Interface e contraste

As cores da arte identificam os produtos, mas não substituem cores semânticas da interface. Horizon Teal continua reservado a interação, foco e seleção. Sucesso, aviso, perigo e informação usam seus tokens próprios. Elevação permanece neutra e a UI continua funcional em temas claro, escuro e de sistema.

## Linguagem

- “Runner” é SAVANNAZ Cheetah; “Control Room” é SAVANNAZ Lion.
- Não renomeie permissões, variáveis, endpoints ou campos persistidos apenas para exibir a marca.
- Erros orientam recuperação, não expõem exceções e mantêm o identificador de suporte.
