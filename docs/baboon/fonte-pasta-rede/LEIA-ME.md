# Fonte de exemplo: pasta de rede (modo ferramentas)

Esta Fonte permite que um Assistente procure documentos em uma pasta (local ou de rede) e entregue os arquivos para quem pergunta.

## Os dois modos de uma Fonte

O Lion descobre o modo sozinho quando você envia o ZIP. Ele lê o `fonte.py` sem executar.

| | Modo ferramentas (este exemplo) | Modo responder |
|---|---|---|
| Como ativar | Funções públicas no `fonte.py` | Uma função `responder` no `fonte.py` |
| Quem escreve a resposta | A IA do Lion (o provedor do assistente) | O próprio código da Fonte |
| Provedor de IA no assistente | Obrigatório | Não usa |
| Outras fontes no mesmo assistente | Pode ter várias | Não: a Fonte fica sozinha |
| Para onde vão os dados | Para o provedor escolhido no Lion | Para onde o código mandar; o Lion não controla, e isso é responsabilidade da TI |

Na tela, os dois modos aparecem como **Ferramentas da IA do Lion** (modo ferramentas) e **Responde sozinha** (modo responder).

O exemplo do modo responder está em `../fonte-responder-claude`.

## Onde fica cada coisa

| Peça | Onde | O que guarda |
|---|---|---|
| Provedor de IA | **Inteligência artificial > Assistentes > Provedores de IA** | A IA do Lion e a chave dela |
| Fonte de conhecimento | **Inteligência artificial > Assistentes > Fontes de conhecimento** | Este ZIP, a configuração e, se precisar, uma credencial do Cofre |
| Assistente | **Inteligência artificial > Assistentes > Assistentes** | As fontes, o provedor, as **Instruções** e os perfis |

O jeito de responder de cada assistente fica no campo **Instruções** dele, não no código da Fonte. Exemplo: "Responda só com o que estiver nos documentos. Se não encontrar, diga que não encontrou e indique o contato do RH." Sem uma regra assim, a IA pode completar com conhecimento geral.

## Como a IA do Lion usa este arquivo

1. Cada função **pública** (nome sem `_` no início) vira uma ferramenta. Aqui são `buscar` e `listar`.
2. A IA lê a **docstring** de cada função para decidir quando chamá-la. Escreva a docstring como uma instrução curta.
3. A IA pode chamar as funções até **5 vezes** por pergunta e depois escreve a resposta, citando os arquivos.
4. Funções com `_` no início (como `_pasta`) são internas: a IA não vê.
5. `baixar` é opcional. Sem ela, os arquivos citados não têm botão de download.

## O que ela faz

- Procura as palavras da pergunta no **nome** de todos os arquivos da pasta e das subpastas.
- Procura também no **conteúdo** de `.txt`, `.md`, `.csv`, `.log` e `.docx`.
- Para `.pdf`, `.xlsx`, `.pptx` e `.doc`, procura **só pelo nome**.
- `baixar` só entrega arquivos de dentro da pasta configurada.

Ela usa apenas a biblioteca padrão do Python, então não precisa de `requirements.txt`.

A Fonte roda numa máquina de IA (um Device com Função **IA** ou **RPA e IA**, em **Dispositivos**), nunca no Lion. Sem uma máquina de IA online e liberada, o assistente responde que não há máquina disponível. A pasta configurada precisa ser acessível pela conta Windows de execução desse Device.

## Como publicar

1. Crie um ZIP com o `fonte.py` **na raiz** do ZIP, sem pasta em volta.
2. No SAVANNAZ, abra **Inteligência artificial > Assistentes > Fontes de conhecimento > Nova fonte**.
3. Envie o ZIP e preencha a configuração:

   ```json
   { "pasta": "\\\\servidor\\qualidade" }
   ```

   Sem `"pasta"`, a Fonte usa a pasta `documentos` que vier dentro do ZIP (é assim que a demo funciona; os arquivos de exemplo estão em `exemplo-documentos`).

   As opções são:
   - `max_arquivos` (padrão 3000);
   - `tempo_maximo_segundos` (padrão 15, máximo 18).

4. Se a conta que roda o Lion **não** tiver acesso à pasta de rede, ligue uma credencial do Cofre com os campos `usuario` e `senha`.
5. Use **Versões e teste** para ver o tipo e as funções que o Lion achou. Escolha a função e faça um teste antes de ligar a Fonte a um Assistente.
6. O Lion não deixa publicar um assistente cuja Fonte ainda não tem versão.

## Limites do SAVANNAZ

| Item | Limite |
|---|---|
| ZIP | até 20 MB |
| Cada função (`buscar`, `listar`...) | até 20 segundos |
| Funções por Fonte | até 10 |
| Chamadas da IA por pergunta | até 5 |
| `baixar` | até 60 segundos e 50 MB |
| Resultados | 10 por pergunta |

## Escrever a sua própria Fonte

No modo ferramentas, escreva uma ou mais funções públicas. Cada uma recebe o texto que a IA mandar:

```python
def buscar(texto, contexto):
    """Procura documentos pelas palavras. Use para perguntas sobre normas."""
    # contexto = {"config": {...}, "credencial": {...} ou None}
    return [{"texto": "trecho", "arquivo": "nome exibido", "referencia": "id para baixar"}]
    # ou um texto simples: return "resultado em texto"

def baixar(referencia, contexto):   # opcional
    return ("nome.pdf", conteudo_em_bytes)
```

Cada função devolve no máximo 10 trechos.

Bibliotecas extras (por exemplo, `pypdf`) vão num `requirements.txt` **na raiz** do ZIP, ao lado do `fonte.py`, uma por linha e **com versão fixa**, igual aos robôs:

```text
pypdf==5.1.0
```

O envio é recusado se algum pacote estiver sem versão (`pypdf`), com versão solta (`pypdf>=5`) ou vier de endereço, caminho ou `git+`. A mensagem diz o arquivo, a linha e um exemplo de correção.

A máquina de IA instala os pacotes uma vez por versão da Fonte, num ambiente só dela. A primeira pergunta depois de publicar pode demorar enquanto a instalação acontece.

A mensagem de erro de uma exceção nunca aparece na tela. Aparecem só o tipo do erro e a linha do `fonte.py` onde ele aconteceu.
