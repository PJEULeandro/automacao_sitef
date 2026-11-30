# Automacao SiTef com Playwright

Automacao dos relatorios e downloads do portal SiTef para Windows, usando
Playwright para controlar o navegador e aguardar os downloads.

## Instalar e executar

1. Instale Python 3.
2. Copie `.env.example` para `.env` e preencha as credenciais e os caminhos.
3. Execute `Mover.bat`. Ele cria o ambiente virtual, instala as dependencias,
   instala o Chromium do Playwright e executa o fluxo completo (modo 1).

Para executar um modo diretamente:

```powershell
.\.venv\Scripts\python.exe app.py 1
.\.venv\Scripts\python.exe app.py 2
```

- `1`: consulta as transacoes de ontem, gera o XLSX e baixa o relatorio.
- `2`: baixa o primeiro arquivo disponivel, sem gerar um novo relatorio.

A automacao usa o Chromium em modo headless, sem abrir uma janela. Para
agendar a execucao diaria, configure o Agendador de Tarefas para iniciar
`Mover.bat`; o usuario precisa ter permissao para acessar o portal e a pasta
de destino.

## Configuracao por computador

- `USU_PJEU`, `USU_ACM`, `PASS_PJEU` e `PASS_ACM`: credenciais das contas.
  `PASS` pode ser usado como senha comum.
- `URL_SITEF`: endereco do portal; o codigo inclui o endereco padrao.
- `CAMINHO_CHROME`: opcional; caminho para um executavel do Chrome. Vazio usa
  o Chromium instalado pelo Playwright.
- `CAMINHO_PERFIL`: opcional; vazio usa pastas separadas em `%LOCALAPPDATA%`
  para cada conta.
- `DIRETORIO_DOWNLOADS`: opcional; vazio usa a pasta Downloads do usuario.
- `PASTA_DESTINO`: configure uma pasta gravavel. O padrao do codigo e um
  compartilhamento de rede interno, que so funciona em computadores com acesso
  a essa rede.

Cada computador precisa ter acesso ao portal, credenciais validas e permissao
de escrita no destino. O arquivo `.env` e os perfis do navegador contem dados
sensíveis; nao os compartilhe nem os inclua em backups sem protecao.
