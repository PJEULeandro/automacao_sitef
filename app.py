import argparse
import os
import shutil
import time
from datetime import date, timedelta
from pathlib import Path

from dotenv import load_dotenv
from playwright.sync_api import (
    Locator,
    Page,
    TimeoutError as PlaywrightTimeoutError,
    sync_playwright,
    expect,
)


PASTA_PROJETO = Path(__file__).resolve().parent
load_dotenv(PASTA_PROJETO / ".env")

URL_SITEF = os.getenv(
    "URL_SITEF", "https://sitefexpress1.softwareexpress.com.br/sitefweb"
).strip()
CAMINHO_CHROME = os.getenv("CAMINHO_CHROME", "").strip()
CAMINHO_PERFIL = Path(
    os.getenv("CAMINHO_PERFIL")
    or os.path.join(
        os.getenv("LOCALAPPDATA", os.path.expanduser("~")),
        "AutomacaoSiTef",
        "chrome_perfil",
    )
)
DIRETORIO_DOWNLOADS = Path(
    os.getenv("DIRETORIO_DOWNLOADS") or os.path.join(os.path.expanduser("~"), "Downloads")
)
PASTA_DESTINO = Path(
    os.getenv("PASTA_DESTINO") or r"\\10.1.10.100\arquivos\registrossitef"
)

CONTAS = ("USU_PJEU", "USU_ACM")
SELETOR_BOTAO_DOWNLOAD = (
    "#idTabViewDownloadArquivos\\:idTabelaArquivosDisponiveis\\:0\\:btnDownloadArquivo"
)
SELETOR_ABA_DETALHES = (
    "#idFormularioRelatorioTransacoesResult\\:tabResult\\:tabDetalhes_header"
)
SELETOR_BOTAO_GERAR_ARQUIVO = (
    "#idFormularioRelatorioTransacoesResult\\:tabResult\\:listaTela\\:listaTela\\:salvar"
)
SELETOR_XLSX = (
    "button[title*='xls' i], a[title*='xls' i], input[title*='xls' i], "
    "[role='button'][title*='xls' i], button[aria-label*='xls' i], "
    "a[aria-label*='xls' i], img[alt*='xls' i], input[value*='xls' i], "
    "img[src*='xls' i], button[title*='excel' i], a[title*='excel' i], "
    "input[title*='excel' i], [role='button'][title*='excel' i], "
    "button[aria-label*='excel' i], a[aria-label*='excel' i], "
    "img[alt*='excel' i], img[src*='excel' i]"
)


def aguardar_locator(page: Page, seletor: str, descricao: str, timeout: int = 30) -> Locator:
    limite = time.monotonic() + timeout
    while time.monotonic() < limite:
        for frame in page.frames:
            localizadores = frame.locator(seletor)
            for indice in range(localizadores.count()):
                elemento = localizadores.nth(indice)
                if elemento.is_visible() and elemento.is_enabled():
                    return elemento
        page.wait_for_timeout(250)
    raise PlaywrightTimeoutError(
        f"Não encontrei um elemento visível e habilitado para {descricao} "
        f"após {timeout} segundos (seletor: {seletor})."
    )


def localizar_campos_login(page: Page, timeout: int = 30) -> tuple[Locator, Locator]:
    limite = time.monotonic() + timeout
    while time.monotonic() < limite:
        for frame in page.frames:
            senhas = frame.locator("input[type='password']")
            campos = frame.locator("input:not([type='hidden'])")
            for indice_senha in range(senhas.count()):
                senha = senhas.nth(indice_senha)
                if not senha.is_visible() or not senha.is_enabled():
                    continue
                for indice_campo in range(campos.count()):
                    usuario = campos.nth(indice_campo)
                    tipo = usuario.get_attribute("type")
                    if (
                        tipo not in ("submit", "button", "checkbox", "password")
                        and usuario.is_visible()
                        and usuario.is_enabled()
                    ):
                        return usuario, senha
        page.wait_for_timeout(250)
    raise PlaywrightTimeoutError(
        "Não encontrei campos de usuário e senha na página nem nos iframes."
    )


def autenticar(page: Page, usuario_env: str) -> None:
    try:
        aguardar_locator(page, 'img[alt="grafico"]', "menu principal", timeout=3)
        print("Sessão SiTef já autenticada.")
        return
    except PlaywrightTimeoutError:
        pass

    sufixo = "ACM" if usuario_env == "USU_ACM" else "PJEU"
    usuario = os.getenv(usuario_env, "").strip()
    senha = os.getenv(f"PASS_{sufixo}") or os.getenv("PASS")
    if not usuario or not senha:
        raise RuntimeError(
            f"Configure {usuario_env} e PASS_{sufixo} (ou PASS) no arquivo .env."
        )

    campo_usuario, campo_senha = localizar_campos_login(page)
    campo_usuario.fill(usuario)
    campo_senha.fill(senha)
    campo_senha.press("Enter")
    aguardar_locator(page, 'img[alt="grafico"]', "menu principal após o login")
    print("Login concluído.")


def abrir_pagina_downloads(page: Page) -> Locator:
    icone_download = aguardar_locator(page, 'img[alt="download"]', "ícone Downloads")
    icone_download.hover()
    aguardar_locator(
        page, "text=Download de Arquivos", "submenu Download de Arquivos"
    ).click()
    return aguardar_locator(
        page, SELETOR_BOTAO_DOWNLOAD, "botão de download da primeira linha"
    )


def gerar_relatorio_ontem(page: Page) -> None:
    aguardar_locator(page, 'img[alt="grafico"]', "menu Transações").hover()
    aguardar_locator(
        page, "#linkRelatorioTransacoes", "link do relatório de transações"
    ).click()

    ontem = (date.today() - timedelta(days=1)).strftime("%d/%m/%Y")
    campo_data_inicial = aguardar_locator(
        page,
        "#idFormularioRelatorioTransacoes\\:periodo\\:idDataInicial_input",
        "data inicial do relatório",
    )
    campo_data_final = aguardar_locator(
        page,
        "#idFormularioRelatorioTransacoes\\:periodo\\:idDataFinal_input",
        "data final do relatório",
    )
    campo_data_inicial.fill(f"{ontem} 00:00:00")
    campo_data_inicial.press("Tab")
    campo_data_final.fill(f"{ontem} 23:59:59")
    campo_data_final.press("Tab")
    print(f"Período preenchido: {ontem}, das 00:00:00 às 23:59:59.")

    aguardar_locator(
        page,
        "#idFormularioRelatorioTransacoes\\:btnPesquisar",
        "botão de pesquisa",
    ).click()

    aba_detalhes = aguardar_locator(
        page, SELETOR_ABA_DETALHES, "aba Detalhes", timeout=60
    )
    aba_detalhes.click()
    expect(aba_detalhes).to_have_attribute("aria-selected", "true", timeout=10_000)

    aguardar_locator(
        page, SELETOR_BOTAO_GERAR_ARQUIVO, "botão para gerar o arquivo"
    ).click()
    aguardar_locator(
        page,
        "text=Usar colunas pré-configuradas",
        "opção de colunas pré-configuradas",
    ).click()
    aguardar_locator(page, SELETOR_XLSX, "opção de exportação XLSX").click()
    print("Geração do arquivo XLSX solicitada.")


def caminho_disponivel(pasta: Path, nome: str) -> Path:
    candidato = pasta / nome
    contador = 1
    while candidato.exists():
        candidato = pasta / f"{Path(nome).stem} ({contador}){Path(nome).suffix}"
        contador += 1
    return candidato


def baixar_e_mover(page: Page, usuario_env: str) -> Path:
    botao_baixar = abrir_pagina_downloads(page)
    with page.expect_download(timeout=180_000) as evento_download:
        botao_baixar.click()

    download = evento_download.value
    nome = Path(download.suggested_filename).name
    if "TRANSACOES_DETALHES" not in nome.upper() or not nome.lower().endswith(".xlsx"):
        raise RuntimeError(
            f"O portal baixou '{nome}', que não parece ser o XLSX de detalhes esperado."
        )

    DIRETORIO_DOWNLOADS.mkdir(parents=True, exist_ok=True)
    arquivo_local = caminho_disponivel(DIRETORIO_DOWNLOADS, nome)
    download.save_as(str(arquivo_local))

    try:
        PASTA_DESTINO.mkdir(parents=True, exist_ok=True)
    except OSError as erro:
        raise RuntimeError(
            f"Não foi possível acessar a pasta de destino {PASTA_DESTINO}: {erro}"
        ) from erro

    arquivo_destino = caminho_disponivel(PASTA_DESTINO, arquivo_local.name)
    shutil.move(str(arquivo_local), str(arquivo_destino))
    print(f"Arquivo de {usuario_env} movido para: {arquivo_destino}")
    return arquivo_destino


def processar_conta(playwright, usuario_env: str, modo: str, ontem: str) -> None:
    sufixo = "_pjeu" if usuario_env == "USU_PJEU" else "_acm"
    perfil = CAMINHO_PERFIL.with_name(CAMINHO_PERFIL.name + sufixo)
    perfil.mkdir(parents=True, exist_ok=True)

    opcoes = {
        "user_data_dir": str(perfil),
        "headless": True,
        "accept_downloads": True,
        "viewport": {"width": 1920, "height": 1080},
        "args": ["--no-first-run", "--no-default-browser-check"],
    }
    if CAMINHO_CHROME:
        caminho_chrome = Path(CAMINHO_CHROME)
        if not caminho_chrome.is_file():
            raise FileNotFoundError(f"CAMINHO_CHROME não existe: {caminho_chrome}")
        opcoes["executable_path"] = str(caminho_chrome)

    print(f"\nIniciando processamento de {usuario_env}.")
    contexto = playwright.chromium.launch_persistent_context(**opcoes)
    try:
        pagina = contexto.pages[0] if contexto.pages else contexto.new_page()
        pagina.goto(URL_SITEF, wait_until="domcontentloaded", timeout=60_000)
        autenticar(pagina, usuario_env)

        if modo == "1":
            gerar_relatorio_ontem(pagina)
            print(f"Baixando relatório gerado de {ontem}...")
        else:
            print(f"Baixando arquivo existente para {usuario_env}...")
        baixar_e_mover(pagina, usuario_env)
        print(f"Processamento de {usuario_env} concluído.")
    finally:
        contexto.close()


def escolher_modo() -> str:
    parser = argparse.ArgumentParser(description="Automação de downloads do portal SiTef.")
    parser.add_argument(
        "modo",
        nargs="?",
        choices=("1", "2"),
        help="1: gerar e baixar relatório de ontem; 2: baixar arquivo existente",
    )
    modo = parser.parse_args().modo
    if modo:
        return modo

    print("Escolha o modo:")
    print("1. Gerar e baixar o relatório de ontem")
    print("2. Baixar arquivos existentes")
    modo = input("Digite 1 ou 2: ").strip()
    if modo not in {"1", "2"}:
        raise ValueError("Opção inválida. Execute novamente e escolha 1 ou 2.")
    return modo


def main() -> None:
    if not URL_SITEF:
        raise ValueError("Configure URL_SITEF no arquivo .env.")

    modo = escolher_modo()
    ontem = (date.today() - timedelta(days=1)).strftime("%d/%m/%Y")
    with sync_playwright() as playwright:
        for usuario_env in CONTAS:
            processar_conta(playwright, usuario_env, modo, ontem)


if __name__ == "__main__":
    main()
