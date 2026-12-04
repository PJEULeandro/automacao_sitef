# Automação SiTef com Playwright

Automação do download e da carga de relatórios do portal SiTef para Windows, utilizando Playwright para controlar o navegador e aguardar os arquivos.

## Instalar e executar

1. Instale o **Python 3**.
2. Copie `.env.example` para `.env` e preencha as credenciais e os caminhos.
3. Execute `Mover.bat`. O script prepara o ambiente e executa o fluxo (`modo 1`): baixa os relatórios PJEU e ACM, transforma os dois e grava as transações no Oracle de produção.

Para executar o fluxo completo em um modo específico:

```powershell
.\.venv\Scripts\python.exe -m automacao_sitef.pipeline 1
.\.venv\Scripts\python.exe -m automacao_sitef.pipeline 2
```

* `1`: consulta as transações do dia anterior e baixa os relatórios PJEU e ACM.
* `2`: sem gerar novos relatórios, baixa para cada conta o primeiro arquivo disponível que tenha `TRANSACOES_DETALHES` no nome.

Os relatórios PJEU e ACM são arquivados em `PASTA_DESTINO`. Para cada execução, o pipeline copia os arquivos baixados para pastas temporárias separadas dentro de `DIRETORIO_DOWNLOADS` (por padrão, `%USERPROFILE%\Downloads`), transforma ambos e carrega PJEU em `PJEU_SITEF_MOV_BAIXADO` e ACM em `PJEU_SITEF_MOV_BAIXADO@ACM`. Após as duas cargas serem confirmadas, os relatórios arquivados são renomeados de `.xlsx` para `._xlsx`, marcando-os como processados. Se alguma etapa falhar, os originais permanecem sem marcação e as cópias temporárias são preservadas para análise. A transformação assume que os dois relatórios têm o mesmo layout de colunas e a mesma chave de movimento. Não são geradas nem atualizadas planilhas consolidadas.

O pipeline impede execuções simultâneas. As duas cargas usam a chave `DATAHORAMOV`, `CODIGOLOJA`, `REDE`, `PDV` e `NSU` com `MERGE`, inserindo somente transações ainda não existentes; linhas sem todos os campos da chave são recusadas. A conexão é com o Oracle de produção, configurada por `ORACLE_PROD_*`; o usuário precisa ter permissão de gravação na tabela local PJEU e no destino ACM acessado pelo database link `@ACM`. Cada conta é confirmada em uma chamada de carga separada; se ACM falhar após PJEU confirmar, a próxima execução pode repetir o `MERGE` de PJEU sem duplicar os movimentos já existentes.

A automação roda o Chromium em modo *headless* (sem interface gráfica). Para agendar a execução diária, configure o **Agendador de Tarefas** do Windows para executar `Mover.bat` com um usuário que tenha permissão no portal e na pasta de destino.
Selecione **Executar estando o usuário conectado ou não**. A conta da tarefa precisa ter acesso ao portal e ao compartilhamento de rede; configure o computador para não entrar em suspensão durante a execução.
Quando as configurações do Telegram estiverem preenchidas, o pipeline envia uma única mensagem final com status, período, arquivos baixados e, separadamente para PJEU e ACM, linhas processadas, inseridas e já existentes. Em caso de falha, a mensagem inclui a etapa e o erro conhecido; falhas no envio são registradas localmente e não alteram o resultado das cargas. Para executar somente os downloads, sem relatório final nem carga no Oracle, use `.\.venv\Scripts\python.exe -m automacao_sitef.app 1`.
Após o login, o aplicativo também tenta ler o aviso de expiração da senha. Se reconhecer os dias restantes, envia alerta nos marcos de 15, 7, 3, 1 e 0 dias; esses alertas continuam separados do relatório final. Se não reconhecer o texto do portal, registra um aviso local e continua o fluxo; a leitura depende da redação exibida pelo SiTef.

## Configuração por máquina

* `USU_PJEU`, `USU_ACM`, `PASS_PJEU` e `PASS_ACM`: credenciais das contas (`PASS` pode ser usado como senha comum).
* `URL_SITEF`: URL do portal SiTef (já possui valor padrão no código).
* `CAMINHO_CHROME`: opcional; caminho para um executável do Google Chrome. Se vazio, usa o Chromium gerenciado pelo Playwright.
* `CAMINHO_PERFIL`: opcional; se vazio, cria perfis separados em `%LOCALAPPDATA%` para cada conta.
* `DIRETORIO_DOWNLOADS`: opcional; se vazio, usa a pasta `Downloads` do usuário.
* `PASTA_DESTINO`: informe um diretório com permissão de escrita. O `.env.example` aponta para `C:\Users\Public\Documents\registrossitef`; se a variável estiver vazia ou ausente, o código usa `\\10.1.10.100\arquivos\registrossitef`, um compartilhamento de rede interno que só funciona em máquinas conectadas a ele.
* `TELEGRAM_BOT_TOKEN` e `TELEGRAM_CHAT_ID`: opcionais; preencha ambos para receber o relatório final e alertas de expiração de senha. Crie o bot pelo BotFather e inicie uma conversa com ele. Não são enviadas credenciais nem dados das transações.
* `ORACLE_PROD_USER`, `ORACLE_PROD_PASSWORD` e `ORACLE_PROD_DSN`: credenciais e endereço do Oracle de produção. O database link `@ACM` deve estar configurado e autorizado no Oracle acessado por esse usuário. `ORACLE_CLIENT_PATH` é opcional; vazio, o driver tenta conectar em modo Thin sem Instant Client. `.\.venv\Scripts\python.exe -m automacao_sitef.conector` executa um teste de leitura no banco de produção; não use esse comando para testar a gravação.

## Estrutura do projeto

* `automacao_sitef/`: código da automação, pipeline, transformação, banco e notificações.
* `tests/`: testes automatizados.
* `Mover.bat`, `.env` e `.env.example`: inicialização e configuração local.

Para executar os testes:

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```


> **Escopo:** Esta automação foi criada exclusivamente para agilizar a coleta de relatórios — substituindo uma rotina antes feita manualmente — e não substitui nem se confunde com as demais demandas ou filas da equipe de TI.