# Automação SiTef com Playwright

Automação da geração e do download de relatórios do portal SiTef para Windows, utilizando Playwright para controlar o navegador e aguardar os arquivos.

## Instalar e executar

1. Instale o **Python 3**.
2. Copie `.env.example` para `.env` e preencha as credenciais e os caminhos.
3. Execute `Mover.bat`. O script cria o ambiente virtual, instala as dependências e o Chromium do Playwright, e executa o fluxo completo (`modo 1`).

Para rodar um modo específico diretamente:

```powershell
.\.venv\Scripts\python.exe app.py 1
.\.venv\Scripts\python.exe app.py 2
```

* `1`: consulta as transações do dia anterior, gera o `.xlsx` e baixa o relatório.
* `2`: sem gerar um novo relatório, baixa o primeiro arquivo da lista se ele for um `.xlsx` com `TRANSACOES_DETALHES` no nome.

A automação roda o Chromium em modo *headless* (sem interface gráfica). Para agendar a execução diária, configure o **Agendador de Tarefas** do Windows para executar `Mover.bat` com um usuário que tenha permissão no portal e na pasta de destino.
Selecione **Executar estando o usuário conectado ou não**. A conta da tarefa precisa ter acesso ao portal e ao compartilhamento de rede; configure o computador para não entrar em suspensão durante a execução.

## Configuração por máquina

* `USU_PJEU`, `USU_ACM`, `PASS_PJEU` e `PASS_ACM`: credenciais das contas (`PASS` pode ser usado como senha comum, caso aplicável).
* `URL_SITEF`: URL do portal SiTef (já possui valor padrão no código).
* `CAMINHO_CHROME`: opcional; caminho para um executável do Google Chrome. Se vazio, usa o Chromium gerenciado pelo Playwright.
* `CAMINHO_PERFIL`: opcional; se vazio, cria perfis separados em `%LOCALAPPDATA%` para cada conta.
* `DIRETORIO_DOWNLOADS`: opcional; se vazio, usa a pasta `Downloads` do usuário.
* `PASTA_DESTINO`: informe um diretório com permissão de escrita. O `.env.example` aponta para `C:\Users\Public\Documents\registrossitef`; se a variável estiver vazia ou ausente, o código usa `\\10.1.10.100\arquivos\registrossitef`, um compartilhamento de rede interno que só funciona em máquinas conectadas a ele.


> **Escopo:** Esta automação foi criada exclusivamente para agilizar a coleta de relatórios — substituindo uma rotina antes feita manualmente — e não substitui nem se confunde com as demais demandas ou filas da equipe de TI.