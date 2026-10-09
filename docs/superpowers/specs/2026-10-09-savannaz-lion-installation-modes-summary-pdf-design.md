# SAVANNAZ Lion — modos de instalação e resumo PDF

**Data:** 2026-10-09  
**Status:** aprovado para planejamento  
**Escopo:** instalador nativo Windows do SAVANNAZ Lion

## 1. Objetivo

Reestruturar o assistente de instalação do SAVANNAZ Lion para oferecer dois fluxos claramente distintos:

- **Expressa:** instalação sem preenchimento de campos, com decisões seguras e automáticas.
- **Personalizada:** controle explícito de destino, rede, banco de dados e identidade administrativa.

Ao final de uma instalação validada, o instalador deve gerar um relatório PDF no diretório escolhido, com identidade visual SAVANNAZ e informações suficientes para operação, auditoria e suporte, sem expor segredos.

## 2. Princípios

1. A instalação Expressa não solicita dados ao usuário.
2. Valores automáticos são apresentados antes de qualquer alteração no computador.
3. A instalação Personalizada mantém escolhas editáveis e adiciona seleção real de diretório.
4. Toda configuração é revalidada imediatamente antes da instalação.
5. Senhas, tokens, chaves e strings de conexão completas nunca são exibidos ou registrados.
6. O resultado mostrado ao usuário corresponde ao estado efetivamente validado na máquina.
7. O instalador não declara sucesso completo sem gerar e validar o PDF de resumo.
8. Uma falha apenas na geração do relatório não deve destruir uma instalação operacional; deve produzir um estado recuperável com nova tentativa.

## 3. Abordagem técnica escolhida

O relatório será gerado nativamente no processo .NET do instalador com **PDFsharp/MigraDoc**, de forma offline e autocontida.

### Motivos

- não depende de navegador, WebView, serviço externo ou impressora virtual;
- permite empacotamento junto ao executável do instalador;
- oferece recursos suficientes para o documento estruturado e brandado;
- usa licenciamento permissivo;
- reduz a superfície operacional quando comparado a uma conversão HTML para PDF.

O gerador será isolado atrás de um contrato próprio, permitindo substituir a biblioteca sem alterar o fluxo do instalador.

## 4. Jornada da instalação Expressa

### 4.1 Seleção do modo

O usuário escolhe **Instalação Expressa**. A interface explica que o instalador utilizará banco local gerenciado, portas disponíveis e o diretório recomendado.

### 4.2 Configuração automática

O instalador cria um plano sem campos editáveis:

- diretório: `C:\Program Files\Savannaz\Lion`;
- banco: PostgreSQL local gerenciado;
- nome do banco: `savannaz`;
- usuário técnico do banco: `savannaz`;
- usuário inicial: `superadmin`;
- senha administrativa, senha do banco e chaves internas: geradas criptograficamente;
- porta preferencial do Lion: `9000`;
- porta preferencial do PostgreSQL: `5432`.

### 4.3 Resolução de portas

O resolvedor tenta primeiro as portas preferenciais. Se houver conflito, procura automaticamente portas livres, de forma determinística, em faixas delimitadas:

- Lion: `9000–9099`;
- PostgreSQL local: `5432–5531`.

As portas de Lion e PostgreSQL não podem coincidir. Portas pertencentes a uma instalação SAVANNAZ válida em processo de reparo podem ser reutilizadas; portas ocupadas por processos não gerenciados são rejeitadas.

O resultado é mostrado em uma tela somente leitura. Quando ocorrer substituição, a interface informa a porta preferencial e a porta efetiva.

### 4.4 Revalidação e concorrência

As portas são revalidadas imediatamente antes da primeira alteração persistente. Se uma porta tiver sido ocupada após a revisão:

1. o plano Express é recalculado;
2. as novas portas são revalidadas;
3. a interface é atualizada;
4. o instalador tenta novamente, com limite explícito de tentativas;
5. se a faixa for esgotada, nenhuma alteração começa e é exibida uma falha acionável.

O worker recebe as portas resolvidas e registra como resultado somente os valores realmente usados.

### 4.5 Etapas visíveis

1. Escolha da experiência.
2. Resumo automático, somente leitura.
3. Revisão e confirmação.
4. Progresso da implantação.
5. Conclusão e botão **Finalizar**.

O usuário não preenche campos no fluxo Express.

## 5. Jornada da instalação Personalizada

O fluxo Personalizado preserva a configuração explícita e organiza as escolhas nas seguintes etapas:

1. Escolha da experiência.
2. Destino da instalação.
3. Rede e acesso.
4. Banco de dados.
5. Administração inicial.
6. Revisão.
7. Progresso.
8. Conclusão.

### 5.1 Seleção do destino

A etapa de destino contém:

- campo com caminho absoluto;
- botão **Escolher pasta**;
- seletor nativo de diretório do Windows;
- indicação do volume e espaço disponível;
- indicação de permissões necessárias;
- validação antes de avançar e antes de instalar.

O valor permanece preservado ao navegar entre etapas.

### 5.2 Regras do destino

O caminho deve:

- ser absoluto e normalizado;
- estar em volume local compatível;
- possuir espaço suficiente para payload, banco local, atualização e margem operacional;
- permitir criação e escrita com os privilégios do instalador;
- não ser a raiz do volume;
- não apontar para diretórios temporários, perfil de navegador, lixeira ou outra localização insegura;
- preservar uma instalação SAVANNAZ reconhecida quando o fluxo for de reparo ou atualização.

O instalador mostra o motivo exato de qualquer rejeição.

## 6. Modelo de estado do assistente

O modelo atual baseado apenas em uma sequência fixa de campos será evoluído para suportar:

- etapas condicionais por modo;
- campos editáveis e valores somente leitura;
- ações de etapa, como seleção de diretório;
- revisão estruturada do plano;
- estado de instalação separado do estado de navegação;
- tela de conclusão persistente, sem fechar automaticamente a janela;
- resultado enriquecido com configurações efetivas e artefatos gerados.

O `InstallPlan` continuará sendo o contrato imutável enviado ao worker. Um resolvedor produzirá o plano efetivo antes da execução. O resultado da execução retornará os valores realmente aplicados, o estado dos serviços, a duração, a referência diagnóstica e o caminho do relatório.

## 7. Relatório de instalação

### 7.1 Arquivo

Nome padrão:

`SAVANNAZ-Lion-Installation-Summary.pdf`

Destino:

`<diretório efetivo de instalação>\SAVANNAZ-Lion-Installation-Summary.pdf`

O arquivo é gravado de forma atômica: primeiro em um arquivo temporário no mesmo volume, depois validado e promovido ao nome definitivo.

### 7.2 Conteúdo

O documento incluirá:

- marca SAVANNAZ e identificação SAVANNAZ Lion;
- versão do produto, instalador e payload;
- data, horário, duração e fuso horário;
- referência única da instalação;
- nome do computador, versão do Windows e arquitetura;
- modo Express ou Personalizado;
- diretório efetivo;
- URL de acesso;
- portas preferenciais e efetivas, quando houver substituição;
- modo, host, porta e nome do banco;
- usuários criados e seus papéis, sem credenciais;
- serviços Windows instalados, nomes técnicos, inicialização e estado final;
- componentes e versões relevantes;
- resultado dos health checks;
- estado do firewall quando aplicável;
- orientações de primeiro acesso, backup, atualização e suporte;
- hash SHA-256 do manifesto técnico sanitizado usado para produzir o documento.

### 7.3 Informações proibidas

O documento e o manifesto sanitizado não podem conter:

- senhas;
- tokens;
- chaves criptográficas;
- conteúdo de arquivos secretos;
- string de conexão com credenciais;
- linha de comando com segredo;
- variáveis de ambiente sensíveis.

Uma política de campos permitidos será usada em vez de tentar remover segredos depois da serialização.

### 7.4 Identidade visual

O PDF seguirá o Horizon Circuit em versão clara para legibilidade e impressão:

- fundo claro mineral;
- verde profundo e ciano SAVANNAZ;
- dourado reservado a marcos e validações;
- cabeçalho com assinatura Lion;
- cards compactos para estado, rede, dados e serviços;
- ícones vetoriais simples;
- rodapé com referência e paginação;
- contraste compatível com leitura e impressão monocromática.

## 8. Persistência e regeneração

Além do PDF, um manifesto técnico sanitizado e protegido será armazenado em:

`%ProgramData%\Savannaz\Lion\install\installation-summary.json`

Esse manifesto:

- contém apenas campos permitidos;
- permite regenerar o PDF;
- serve ao reparo e ao suporte;
- recebe ACL administrativa;
- não substitui o arquivo de configuração operacional.

Se a geração do PDF falhar após a aplicação estar saudável, o instalador entra em estado **Instalado — relatório pendente**, mantém os serviços e oferece **Tentar gerar novamente**. O botão **Finalizar** somente é habilitado quando o PDF existir e passar pela validação.

## 9. Conclusão da instalação

A tela final exibe:

- status geral;
- URL de acesso;
- diretório instalado;
- portas efetivas;
- estado dos serviços;
- caminho do PDF;
- botões **Abrir SAVANNAZ Lion**, **Abrir pasta**, **Abrir resumo** e **Finalizar**.

A janela não fecha automaticamente após sucesso.

## 10. Tratamento de erros

- Erros anteriores a alterações persistentes encerram o fluxo sem rollback.
- Erros durante a implantação acionam rollback conforme a política existente.
- Erros de relatório após uma implantação saudável não removem serviços ou dados; ficam recuperáveis.
- Mensagens técnicas permanecem copiáveis e sanitizadas.
- Toda falha recebe referência diagnóstica.
- A interface distingue claramente falha, cancelamento, sucesso e sucesso operacional com relatório pendente.

## 11. Testes e critérios de aceitação

### 11.1 Expressa

- não apresenta campos editáveis;
- conclui usando padrões quando as portas estão livres;
- seleciona portas alternativas quando `9000` ou `5432` estão ocupadas;
- informa alterações antes da instalação;
- revalida e recupera de disputa de porta;
- falha com mensagem acionável se a faixa estiver esgotada.

### 11.2 Personalizada

- permite selecionar e editar o diretório;
- preserva o diretório ao navegar;
- rejeita caminhos inseguros ou sem espaço/permissão;
- instala integralmente em caminho com espaços e caracteres válidos;
- mantém portas, banco e administrador configuráveis.

### 11.3 Relatório

- existe no diretório efetivo ao concluir;
- começa com assinatura PDF válida e pode ser aberto;
- contém as configurações efetivamente aplicadas;
- não contém nenhum segredo conhecido ou marcador sensível;
- é regenerável a partir do manifesto sanitizado;
- apresenta corretamente múltiplas páginas, textos longos e caracteres portugueses;
- é renderizado e inspecionado visualmente em tema claro.

### 11.4 Regressão operacional

- instalação limpa;
- reparo da mesma versão;
- atualização sobre instalação reconhecida;
- banco local e externo;
- falha e rollback;
- execução do artefato final empacotado em Windows x64;
- testes automatizados existentes permanecem aprovados.

## 12. Fora de escopo

- inclusão de senhas ou credenciais no relatório;
- reserva permanente de portas antes do serviço existir;
- geração do PDF por serviço remoto;
- alteração do protocolo de comunicação do Runner/Cheetah;
- assinatura digital com certificado não fornecido.

