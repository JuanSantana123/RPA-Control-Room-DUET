# SAVANNAZ — diretrizes de marca

## Ideia central

Horizon Circuit representa fluxos distintos que se encontram, atravessam a operação e voltam a se separar com rastreabilidade. A identidade deve parecer tecnológica, precisa e confiável, sem perder a relação orgânica com uma savana: território amplo, coordenação e adaptação.

## Arquitetura de nomes

| Marca | Papel no produto | Acento implementado |
|---|---|---|
| SAVANNAZ | ecossistema e marca-mãe | Horizon Circuit, superfícies minerais e Horizon Teal de interação |
| SAVANNAZ Lion | governo e orquestração | olive |
| SAVANNAZ Cheetah | runners e execução | amber |
| SAVANNAZ Weaver | construção e componentes | horizon teal |
| SAVANNAZ Rhino | credenciais e limites de acesso | mineral |
| SAVANNAZ Meerkat | observabilidade e resposta operacional | teal |

Os nomes completos aparecem em instaladores, onboarding, contexto de produto e documentação. Em navegação já contextualizada, o rótulo funcional pode prevalecer para reduzir ruído.

## Marca Horizon Circuit

- Fontes oficiais: `frontend/public/brand/savannaz-mark.svg`, versão monocromática e `SavannazMark.tsx`.
- Use a marca completa quando houver ao menos 132 px de largura; use `compact` em iconografia, sidebar recolhida e favicon.
- Preserve área livre equivalente ao diâmetro do nó circular de origem em todos os lados.
- Tamanho mínimo recomendado: 24 px para o símbolo e 112 px para marca com wordmark.
- `tone="auto"` acompanha o tema; `light`, `dark` e `monochrome` só devem ser usados quando o fundo já for conhecido.
- O nome é sempre `SAVANNAZ` em caixa alta. Não redesenhe o símbolo, não altere a relação entre linhas/nós, não incline, não aplique gradiente decorativo e não substitua por emoji de animal.

## Cor e contraste

As cores canônicas vivem em `frontend/src/styles/tokens.css`. Oliva e âmbar identificam marca/produto; Horizon Teal indica interação. Elevação é sempre neutra e seleção de texto usa os tokens semânticos `--selection-*`, sem brilho ou sombra colorida. Sucesso, aviso, perigo e informação são semânticos e nunca devem ser usados apenas para “decorar” uma família de produto. Texto ou iconografia acompanha qualquer estado que dependa de cor.

## Linguagem

- Tom direto, calmo e orientado à próxima ação.
- “Runner” é SAVANNAZ Cheetah; “Control Room” é SAVANNAZ Lion quando a distinção operacional for necessária.
- Não renomeie permissões, variáveis, endpoints ou campos persistidos apenas para exibir a marca. A camada de apresentação traduz esses identificadores.
- Erros não culpam o operador, não expõem exceções e informam como recuperar ou onde encontrar o identificador de suporte.

## Assets e compatibilidade

As marcas de produto estão em `frontend/public/brand/{lion,cheetah,weaver,rhino,meerkat}.svg`. Contratos ativos usam somente identificadores `SAVANNAZ_*`; a leitura de configurações anteriores fica confinada ao adaptador temporário documentado.
