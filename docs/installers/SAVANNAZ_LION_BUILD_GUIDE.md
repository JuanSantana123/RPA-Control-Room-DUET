# Guia de build — instalador SAVANNAZ Lion

Este guia explica como gerar, a partir do código-fonte, o instalador do Control Room: `SAVANNAZ-Lion-Setup-<versão>-win-x64.exe`. Para instalar o `.exe` já pronto, consulte o [Guia do operador do SAVANNAZ Lion](SAVANNAZ_LION_OPERATOR_GUIDE.md).

O `.exe` gerado é offline e autossuficiente. Ele já leva o .NET, o Python 3.12 com as dependências, o PostgreSQL e o WinSW, que registra os serviços do Windows. O build não é offline: ele precisa de internet.

## O que precisa ter na máquina de build

| Item | Versão | Para que serve | Como verificar |
|---|---|---|---|
| Windows x64 | 10 ou 11 | Compilação WPF e binários Windows | — |
| Git | qualquer | Obter o código | `git --version` |
| Python com pip | 3.12 | Rodar o script de build e baixar as dependências offline | `python --version` |
| Node.js LTS com npm | 20 ou mais recente | Build de produção do frontend | `node --version` |
| .NET SDK | 8 ou mais recente (SDK, não só o runtime) | Publicar os hosts nativos do Lion e do Cheetah | `dotnet --list-sdks` |
| PostgreSQL x64 | o que será embarcado (testado com 18.6) | Os binários são copiados para dentro do instalador | `"C:\Program Files\PostgreSQL\18\bin\postgres.exe" --version` |
| Visual Studio Build Tools | 2022, componente C++ x64 (`Microsoft.VisualStudio.Component.VC.Tools.x86.x64`) | Compilar o pgvector contra o PostgreSQL embarcado | `"C:\Program Files (x86)\Microsoft Visual Studio\Installer\vswhere.exe" -latest -requires Microsoft.VisualStudio.Component.VC.Tools.x86.x64 -property installationPath` |
| Internet | — | pip, npm, NuGet e os downloads fixados | — |
| Espaço livre | cerca de 3 GB | Cache, payload, bundle e publicação | — |

Instalação rápida com `winget`:

```powershell
winget install Git.Git
winget install Python.Python.3.12
winget install OpenJS.NodeJS.LTS
winget install Microsoft.DotNet.SDK.8
winget install PostgreSQL.PostgreSQL.18
winget install Microsoft.VisualStudio.2022.BuildTools --override "--quiet --wait --add Microsoft.VisualStudio.Workload.VCTools --includeRecommended"
```

Abra um terminal novo depois de instalar, para que o `PATH` seja atualizado. O `dotnet` precisa estar no `PATH`. O PostgreSQL só precisa estar instalado nesta máquina: o build copia `bin`, `lib`, `share` e `server_license.txt`. O serviço local dele não é usado. O build lê os cabeçalhos (`include\server`) e o `lib\postgres.lib` dessa pasta para compilar o pgvector, sem gravar nada nela.

### Combinação testada

O build completo foi validado em 10/12/2026, no Windows 11 Pro x64, com:

| Ferramenta | Versão |
|---|---|
| Python | 3.12.3 |
| Node.js / npm | 24.20.0 / 11.19.0 |
| .NET SDK | 8.0.428 |
| PostgreSQL | 18.6 |
| MSVC (VS 2022 Build Tools) | 14.44.35207 |
| pgvector | 1.0.0 (commit `5ffa949c3f286ec8fe3b37ec4c17dd24d2522afc`) |

Versões mais novas dentro dos mínimos da tabela devem funcionar. Se algo falhar, comece usando esta combinação.

O script de build usa apenas a biblioteca padrão do Python. Não é preciso criar venv nem instalar o `requirements.txt` para gerar o instalador.

## Gerar o instalador

Na raiz do repositório:

```powershell
python -m installer_tooling.windows.lion.build_release --version 1.0.1 --postgres-root "C:\Program Files\PostgreSQL\18"
```

Resultado:

- `installers\artifacts\SAVANNAZ-Lion-Setup-1.0.1-win-x64.exe`
- `installers\artifacts\SAVANNAZ-Lion-Setup-1.0.1-win-x64.exe.sha256`

O primeiro build leva alguns minutos; os seguintes reaproveitam o cache. O `.exe` tem cerca de 590 MB, porque leva dois hosts .NET self-contained com os desinstaladores, o template do Cheetah, o Python e o PostgreSQL. O terminal mostra no final o caminho, o tamanho, o SHA-256 e o estado da assinatura. As pastas `installers\artifacts` e `.artifacts` ficam fora do Git.

### Opções

| Opção | Efeito |
|---|---|
| `--version X.Y.Z` | Obrigatória. Apenas números, por exemplo `1.0.1`. |
| `--postgres-root <pasta>` | Obrigatória. Pasta do PostgreSQL x64 instalado. |
| `--output-dir <pasta>` | Onde gravar o `.exe`. Padrão: `installers\artifacts`. |
| `--work-dir <pasta>` | Área de trabalho e cache de downloads. Padrão: `.artifacts\lion-build`. |
| `--vcvars64 <arquivo>` | `vcvars64.bat` do Visual Studio Build Tools. Padrão: localizado pelo `vswhere`. |
| `--skip-frontend-build` | Reaproveita `frontend\dist`. Use só se você acabou de rodar o build do frontend. |
| `--payloads-only` | Para depois de montar o payload offline. Não exige .NET; serve para validar a primeira metade. |

### O que o script faz

1. **Pré-requisitos:** lê `packaging/windows/lion/payload-sources.json`, valida a pasta do PostgreSQL e a versão dele, confere se existe um .NET SDK 8 ou mais recente e localiza o Visual Studio Build Tools com C++.
2. **Downloads fixados:** baixa o Python 3.12.3 embutido, o WinSW 2.12.0 e a licença do WinSW. Cada arquivo só é aceito se o SHA-256 bater com o valor fixado. Os downloads ficam em cache e não são repetidos.
3. **Runtime do Cheetah:** repõe em `agent/runtime/python` os arquivos `.pyd` que o Git não versiona (veja Limitações) e confere os binários do agente contra `packaging/windows/manifests/dependencies.json`.
4. **Dependências do Lion:** `pip install --target` de `packaging/windows/lion/runtime_requirements.lock`, só com wheels `win_amd64` para CPython 3.12.
5. **Frontend:** `npm ci` e `npm run build` em `frontend`. O build roda sempre, para não embarcar uma interface antiga.
6. **pgvector:** baixa o código-fonte do pgvector 1.0.0 no commit fixado, confere o SHA-256 do arquivo e o da licença e compila com `nmake /F Makefile.win` (alvo padrão, nunca `install`) contra o PostgreSQL de `--postgres-root`. O resultado é `vector.dll`, `vector.control` e os scripts `vector--*.sql`.
7. **Payload offline:** junta Python, dependências, PostgreSQL com o pgvector e WinSW e gera `payload-manifest.json`.
8. **Bundle:** copia a aplicação, o frontend, os scripts e os serviços, publica o template nativo do Cheetah (que o Lion usa para gerar instaladores de dispositivo) e gera `bundle-manifest.json` com o SHA-256 de cada arquivo.
9. **Instalador nativo:** roda `dotnet publish` de `installers/src/Savannaz.Lion.Setup` como `win-x64`, self-contained e single-file.

## Atualizar o Control Room

A cada mudança no código, gere um novo `.exe` com uma **versão maior**:

```powershell
python -m installer_tooling.windows.lion.build_release --version 1.0.3 --postgres-root "C:\Program Files\PostgreSQL\18"
```

Na máquina que já tem o Lion instalado, rode o `.exe` novo. O instalador compara a versão dele com a instalada:

| Versão do `.exe` | Ação |
|---|---|
| maior que a instalada | Atualização |
| igual à instalada | Reparo |
| menor que a instalada | Bloqueado |

Faça backup antes de atualizar. A atualização preserva banco, configuração, repositório e anexos.

## Levar o instalador para outra máquina

1. Copie o `.exe` e o `.sha256`.
2. No destino, confira o hash:

   ```powershell
   (Get-FileHash .\SAVANNAZ-Lion-Setup-1.0.1-win-x64.exe -Algorithm SHA256).Hash
   ```

   O valor deve ser igual ao do arquivo `.sha256`, ignorando maiúsculas e minúsculas.
3. Instale no destino o **Microsoft Visual C++ Redistributable 2015-2022 x64**, se ainda não existir:

   ```powershell
   winget install Microsoft.VCRedist.2015+.x64
   ```

   Sem internet, leve o `vc_redist.x64.exe` baixado do site da Microsoft. O PostgreSQL embutido precisa de `VCRUNTIME140.dll`, `VCRUNTIME140_1.dll` e `MSVCP140.dll`, e o instalador ainda não leva essas DLLs.
4. Execute como administrador. O destino precisa de Windows x64 e pelo menos 2 GB livres. Além do redistribuível, não precisa de internet nem de outra instalação.
5. Siga o [Guia do operador do SAVANNAZ Lion](SAVANNAZ_LION_OPERATOR_GUIDE.md).

Enquanto o `.exe` não tiver assinatura, o Windows SmartScreen mostra um aviso. Para seguir, clique em **Mais informações** e depois em **Executar assim mesmo**.

## Limite de tamanho dos pacotes de robô

Por padrão, o Lion aceita pacotes de robô de até 2 GB, arquivos individuais de até 2 GB, até 4 GB descompactados e até 10.000 arquivos. Para mudar, edite `C:\ProgramData\Savannaz\Lion\config\settings.json` como administrador e adicione:

```json
"robotPackageLimits": {
  "maxUploadMb": 4096,
  "maxFileMb": 4096,
  "maxExtractedMb": 8192,
  "maxFiles": 20000
}
```

Depois reinicie o serviço com `Restart-Service SavannazLion`. Chaves ausentes mantêm o padrão. Valores inválidos voltam ao padrão, e valores acima do teto do Cheetah (8 GB por pacote e por arquivo, 16 GB descompactado, 100.000 arquivos) são reduzidos ao teto; os dois casos aparecem no log do Lion. A proteção contra ZIP bomb (taxa de compressão máxima de 200) não é configurável. Atualizações e reparos do Lion preservam `robotPackageLimits`.

## Limitações conhecidas

- **Sem assinatura:** o artefato sai como `development-unsigned` e só serve para homologação. Release de produção exige assinatura Authenticode confiável e evidência em VM limpa (veja [Decisão de release](../SAVANNAZ_RELEASE_DECISION.md)).
- **Aceite de origem pendente:** os hashes do zip do Python e do WinSW foram fixados no primeiro download feito a partir das URLs oficiais. O `python.exe` do zip confere com o hash já registrado em `dependencies.json`. Uma release ainda precisa do aceite formal de proveniência e licença.
- **Wheels fixados só por versão:** as dependências Python são fixadas por versão em `runtime_requirements.lock`, ainda sem hash por wheel.
- **Visual C++ Redistributable fora do instalador:** o PostgreSQL embutido depende de `VCRUNTIME140.dll`, `VCRUNTIME140_1.dll` e `MSVCP140.dll`. O build copia só `bin`, `lib` e `share`, então o destino precisa ter o redistribuível instalado.
- **Runner do Cheetah compilado fora do repositório:** `agent/SAVANNAZ-Cheetah.exe` e `agent/SAVANNAZ-Cheetah-Service.exe` são gerados com PyInstaller a partir do código do Runner, mantido fora deste repositório. Os hashes ficam em `dependencies.json` e `security/binary-artifacts.json`, mas ainda não há build reprodutível. O Runner lê a configuração em `C:\ProgramData\Savannaz\Cheetah\config.json` e não usa mais `C:\RPA-Agent`.
- **`.pyd` fora do Git:** o padrão `*.py[cod]` do `.gitignore` também ignora `.pyd`, então um clone novo recebe `agent/runtime/python` sem módulos como `_socket.pyd` e `_ssl.pyd`. A etapa 3 repõe esses arquivos a partir do zip oficial verificado. Se algum arquivo presente for diferente do oficial, o build para.

## Problemas comuns

| Mensagem | Causa e solução |
|---|---|
| `.NET SDK 8+ não encontrado` | Instale `Microsoft.DotNet.SDK.8` e abra um terminal novo. Ter só o runtime não basta. |
| `Instalação do PostgreSQL incompleta` | `--postgres-root` deve apontar para a pasta que contém `bin`, `lib`, `share` e `server_license.txt`. |
| `SHA-256 diferente do valor fixado` | O arquivo baixado não é o esperado. Ele foi descartado. Não altere o hash sem nova aceitação de origem. |
| `Runtime Python do Cheetah divergente do oficial` | Algum arquivo em `agent/runtime/python` foi alterado. Restaure-o com `git checkout -- agent/runtime/python` ou apague o arquivo, que o build o repõe. |
| `Falha ao publicar o instalador nativo Lion (código N)` | Rode `dotnet build installers\Savannaz.Installers.sln -c Release` para ver o erro de compilação completo. |
| `Falha ao publicar o template nativo Cheetah` | Mesmo diagnóstico acima. Confira também o acesso ao NuGet (`api.nuget.org`). |
| `Visual Studio Build Tools com C++ (x64) não encontrado` | Instale o Build Tools com o componente C++ x64 (comando `winget` acima) ou informe `--vcvars64`. |
| `PostgreSQL de referência sem arquivos de desenvolvimento` | A pasta de `--postgres-root` precisa ter `include\server` e `lib\postgres.lib`. O instalador oficial do PostgreSQL traz esses arquivos. |
| `Compilação do pgvector falhou` | Leia a saída do `nmake` logo acima da mensagem. A versão do MSVC testada está em "Combinação testada". |
| `Versão inválida` | Use só números, por exemplo `1.0.2`. Sufixos como `-beta` não são aceitos pelo instalador. |
| No destino: `Falha ao inicializar PostgreSQL local.` | Falta o Visual C++ Redistributable 2015-2022 x64 no destino. Instale-o e rode o instalador de novo. |
| No destino: "versão instalada é mais recente" | O `.exe` tem versão menor que a instalada. Gere um novo com versão maior. |
