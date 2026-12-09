import argparse  # Seleciona o modo de gerar ou baixar os relatórios SiTef.
from contextlib import contextmanager  # Mantém o bloqueio ativo durante toda a execução.
from datetime import datetime, timedelta  # Define o período do relatório e a duração do pipeline.
from decimal import Decimal  # Preserva a precisão dos valores monetários enviados ao Oracle.
import os  # Lê configurações do .env e prepara o ambiente do processo do app.
from pathlib import Path  # Monta caminhos dos downloads, arquivos e pastas temporárias.
import re  # Remove credenciais de produção dos erros enviados no resumo.
import shutil  # Copia relatórios arquivados para a pasta temporária de carga.
import subprocess  # Executa o app Playwright que baixa relatórios PJEU e ACM.
import sys  # Reutiliza o Python ativo e lê o modo passado ao pipeline.
import tempfile  # Cria uma pasta isolada para cada execução e seus relatórios.
import traceback  # Registra o detalhe técnico de falhas na execução.
from typing import Generator  # Tipagem do gerador usado pelo bloqueio do pipeline.

from dotenv import load_dotenv  # Carrega configurações Oracle, Telegram e diretórios do projeto.
from filelock import FileLock, Timeout  # Impede que disparos agendados executem juntos.
import pandas as pd  # Converte as linhas transformadas em valores preparados para o Oracle.

from automacao_sitef.conector import (  # Integra as transações SiTef com as tabelas Oracle.
    CHAVE_UNICA_PJEU,  # Define a chave usada para identificar transações já carregadas.
    COLUNAS_TABELA_PJEU,  # Mantém a ordem das colunas exigida pela tabela de destino.
    inserir_transacoes,  # Faz o MERGE das transações na tabela da conta correspondente.
)
from .transformacao import transformar_arquivo  # Converte os XLSX baixados para o formato Oracle.
from .telegram_notifier import enviar_mensagem  # Envia o resultado da carga PJEU/ACM pelo Telegram.


PASTA_PROJETO = Path(__file__).resolve().parents[1]
load_dotenv(PASTA_PROJETO / ".env")

CONTAS = ("PJEU", "ACM")

def formatar_relatorio_execucao(resumo: dict) -> str:
    """Monta o resumo Telegram com downloads e cargas, sem expor nomes de arquivos."""
    inicio = resumo["inicio"]
    fim = resumo["fim"]
    duracao = int((fim - inicio).total_seconds())

    sucesso = resumo["status"] == "SUCESSO"
    icone = "✅" if sucesso else "❌"
    titulo = "SUCESSO" if sucesso else "FALHA"
    modo = (
        "gerar relatório do dia anterior"
        if resumo["modo"] == "1"
        else "baixar relatório disponível"
    )

    contexto = [
        f"{icone} AUTOMAÇÃO SITeF — {titulo}",
        "",
        f"Modo: {modo}",
    ]
    if resumo["modo"] == "1":
        contexto.append(f"Período: {resumo['periodo']}")

    contexto.extend(
        [
            (
                f"Execução: {inicio:%d/%m/%Y %H:%M:%S} → "
                f"{fim:%H:%M:%S} "
                f"({duracao // 60} min {duracao % 60} s)"
            ),
        ]
    )

    blocos = ["\n".join(contexto)]
    total_confirmado = []

    for conta in CONTAS:
        estado_download = resumo["downloads"].get(conta, "Não concluído")
        if estado_download == "Baixado e arquivado":
            download = "✅ concluído"
        else:
            download = f"❌ {estado_download.lower()}"

        carga = resumo["cargas"][conta]
        bloco = [
            conta,
            f"  Download: {download}",
        ]

        if carga["inseridas"] is not None:
            bloco.append(
                "  Carga: "
                f"{_milhar(carga['inseridas'])} inseridas · "
                f"{_milhar(carga['ignoradas'])} já existiam · "
                f"{_milhar(carga['linhas'])} linhas"
            )
            total_confirmado.append(carga)
        elif carga["status"] != "Não iniciada":
            bloco.append("  Carga: ❌ não concluída")

        blocos.append("\n".join(bloco))

    if total_confirmado:
        total_inseridas = sum(
            carga["inseridas"] for carga in total_confirmado
        )
        total_linhas = sum(
            carga["linhas"] for carga in total_confirmado
        )
        blocos.append(
            f"Total confirmado: {_milhar(total_inseridas)} inseridas "
            f"em {_milhar(total_linhas)} linhas."
        )

    if resumo["erro"]:
        blocos.append(
            f"⚠️ Onde parou: {resumo['etapa']}\n"
            f"📄 Detalhe: {resumo['erro']}"
        )

    if resumo["pasta_temporaria"]:
        blocos.append(
            f"📁 Entradas preservadas em: {resumo['pasta_temporaria']}"
        )

    return "\n\n".join(blocos)


def _milhar(numero: int) -> str:
    """Formata números inteiros com ponto como separador de milhar."""
    return f"{numero:,}".replace(",", ".")

# def formatar_relatorio_execucao(resumo: dict) -> str:
#     """Monta a mensagem final com o resultado, os arquivos, a carga e a duração."""
#     inicio = resumo["inicio"]
#     fim = resumo["fim"]
#     duracao = int((fim - inicio).total_seconds())
#     icone = "✅" if resumo["status"] == "SUCESSO" else "❌"
#     modo = (
#         "Gerar relatório do dia anterior"
#         if resumo["modo"] == "1"
#         else "Baixar relatório disponível"
#     )

#     linhas = [
#         f"{icone} RELATÓRIO DA AUTOMAÇÃO SITeF",
#         f"Status: {resumo['status']}",
#         f"Modo: {modo}",
#         f"Período solicitado: {resumo['periodo']}",
#         f"Início: {inicio:%d/%m/%Y %H:%M:%S}",
#         f"Término: {fim:%d/%m/%Y %H:%M:%S}",
#         f"Duração: {duracao // 60} min {duracao % 60} s",
#         "",
#     ]

#     for conta in CONTAS:
#         arquivo = resumo["arquivos"].get(conta)
#         estado = resumo["downloads"].get(conta, "Não concluído")
#         detalhe = f" — {arquivo}" if arquivo else ""
#         linhas.append(f"{conta}: {estado}{detalhe}")

#     linhas.extend(["", "Cargas no Oracle de produção:"])
#     for conta in CONTAS:
#         carga = resumo["cargas"][conta]
#         linhas.append(f"{conta} — status: {carga['status']}")
#         linhas.append(f"{conta} — linhas processadas: {carga['linhas']}")
#         if carga["inseridas"] is not None:
#             linhas.append(
#                 f"{conta} — transações inseridas: {carga['inseridas']}"
#             )
#             linhas.append(f"{conta} — já existentes: {carga['ignoradas']}")
#     if resumo["erro"]:
#         linhas.extend(
#             [
#                 "",
#                 f"Etapa da falha: {resumo['etapa']}",
#                 f"Detalhe: {resumo['erro']}",
#             ]
#         )
#     if resumo["pasta_temporaria"]:
#         linhas.append(
#             f"Pasta temporária restante: {resumo['pasta_temporaria']}"
#         )

#     return "\n".join(linhas)


def resumir_erro(erro: str) -> str:
    """Remove credenciais e limita o detalhe técnico antes de enviá-lo ao Telegram."""
    for variavel in (
        "PASS_PJEU",
        "PASS_ACM",
        "PASS",
        "ORACLE_T_PASSWORD",
        "ORACLE_PROD_PASSWORD",
        "TELEGRAM_BOT_TOKEN",
    ):
        segredo = os.getenv(variavel, "")
        if segredo:
            erro = re.sub(
                rf"(?<!\w){re.escape(segredo)}(?!\w)",
                "[redigido]",
                erro,
            )
    limite = 700
    return erro if len(erro) <= limite else erro[: limite - 3] + "..."


def registrar_downloads_parciais(manifesto: Path, resumo: dict) -> None:
    """Preserva no resumo os downloads concluídos antes de uma falha no app."""
    if not manifesto.is_file():
        return

    for linha in manifesto.read_text(encoding="utf-8").splitlines():
        partes = linha.split("\t", maxsplit=1)
        if len(partes) != 2:
            continue
        conta, caminho = partes
        conta = conta.upper()
        if conta in CONTAS:
            resumo["arquivos"][conta] = Path(caminho).name
            resumo["downloads"][conta] = "Baixado e arquivado"


@contextmanager
def bloquear_execucao() -> Generator[None, None, None]:
    """Evita que dois disparos agendados carreguem relatórios simultaneamente."""
    lock = FileLock(str(PASTA_PROJETO / ".sitef_pipeline.lock"))
    try:
        lock.acquire(timeout=0)
    except Timeout as erro:
        raise RuntimeError(
            "Já existe outra execução do pipeline em andamento."
        ) from erro

    try:
        yield
    finally:
        lock.release()

def linhas_para_oracle(df: pd.DataFrame) -> list[tuple]:
    """Valida a estrutura SiTef e converte cada linha aos tipos esperados pelo Oracle."""
    # O nome da coluna difere entre a transformação e o schema Oracle.
    colunas_transformadas = tuple(
        "TERMINALLOGICA" if coluna == "TERMINALLOGICO" else coluna
        for coluna in COLUNAS_TABELA_PJEU
    )
    if tuple(df.columns) != colunas_transformadas:
        raise RuntimeError(
            "As colunas transformadas não correspondem à estrutura Oracle "
            "esperada para os relatórios PJEU e ACM."
        )

    linhas = []
    for numero_linha, valores in enumerate(
        df.itertuples(index=False, name=None),
        start=1,
    ):
        linha = []
        for coluna, valor in zip(COLUNAS_TABELA_PJEU, valores):
            if coluna in CHAVE_UNICA_PJEU and (
                pd.isna(valor)
                or (isinstance(valor, str) and not valor.strip())
            ):
                raise ValueError(
                    f"Linha {numero_linha} sem valor para a chave {coluna}; "
                    "a carga no Oracle foi interrompida."
                )
            if pd.isna(valor):
                linha.append(None)
                continue
            # Converte tipos pandas/numpy para tipos Python aceitos pelo driver Oracle.
            if isinstance(valor, pd.Timestamp):
                valor = valor.to_pydatetime()
            elif hasattr(valor, "item"):
                valor = valor.item()
            if coluna == "VALOR":
                valor = Decimal(str(valor)).quantize(Decimal("0.01"))
            elif coluna == "NUMEROPARCELAS":
                numero_parcelas = Decimal(str(valor).replace(",", "."))
                if numero_parcelas != numero_parcelas.to_integral_value():
                    raise ValueError(
                        f"Quantidade de parcelas inválida: {valor}"
                    )
                valor = int(numero_parcelas)
            linha.append(valor)
        linhas.append(tuple(linha))
    return linhas


def copiar_downloads_manifestados(
    manifesto: Path,
    pasta_destino: Path,
    pasta_entrada: Path,
) -> dict[str, Path]:
    """Valida o manifesto do app e copia os dois relatórios para a carga isolada."""
    if not manifesto.is_file():
        raise RuntimeError("O aplicativo não registrou os arquivos baixados.")

    arquivos_por_conta = {}
    for linha in manifesto.read_text(encoding="utf-8").splitlines():
        if not linha:
            continue
        try:
            conta, caminho_arquivo = linha.split("\t", maxsplit=1)
        except ValueError as erro:
            raise RuntimeError(
                f"Registro inválido no manifesto de downloads: {linha}"
            ) from erro
        conta = conta.upper()
        arquivo = Path(caminho_arquivo)
        if conta not in CONTAS:
            raise RuntimeError(
                f"Conta inesperada no manifesto de downloads: {conta}"
            )
        if conta in arquivos_por_conta:
            raise RuntimeError(
                f"Mais de um arquivo foi registrado para a conta {conta}."
            )
        if arquivo.parent.resolve() != pasta_destino.resolve():
            raise RuntimeError(
                f"Arquivo baixado fora da pasta de destino esperada: {arquivo}"
            )
        if not arquivo.is_file():
            raise RuntimeError(f"Arquivo baixado não encontrado: {arquivo}")
        arquivos_por_conta[conta] = arquivo

    if set(arquivos_por_conta) != set(CONTAS):
        raise RuntimeError(
            "O aplicativo precisa baixar um relatório para PJEU e outro para ACM."
        )

    # Mantém os arquivos arquivados intactos; a transformação usa cópias temporárias.
    for conta, arquivo in arquivos_por_conta.items():
        pasta_conta = pasta_entrada / conta
        pasta_conta.mkdir(parents=True, exist_ok=True)
        shutil.copy2(arquivo, pasta_conta / arquivo.name)

    return arquivos_por_conta


def validar_destinos_relatorios(arquivos: dict[str, Path]) -> dict[str, Path]:
    """Valida os dois arquivos e calcula marcadores sem sobrescrever os existentes."""
    if set(arquivos) != set(CONTAS):
        raise RuntimeError(
            "Era esperado um relatório arquivado para PJEU e outro para ACM."
        )

    ausentes = [
        str(arquivo)
        for arquivo in arquivos.values()
        if not arquivo.is_file()
    ]
    if ausentes:
        raise FileNotFoundError(
            "Relatórios arquivados não encontrados: " + ", ".join(ausentes)
        )

    destinos = {
        conta: arquivo.with_suffix("._xlsx")
        for conta, arquivo in arquivos.items()
    }
    conflitos = [
        str(destino)
        for destino in destinos.values()
        if destino.exists()
    ]
    if conflitos:
        raise FileExistsError(
            "Já existe arquivo marcado como processado: "
            + ", ".join(conflitos)
        )

    return destinos


def marcar_relatorios_processados(arquivos: dict[str, Path]) -> None:
    """Marca ambos os relatórios após a carga e restaura nomes se a renomeação falhar."""
    renomeados = []
    try:
        destinos = validar_destinos_relatorios(arquivos)
        for conta in CONTAS:
            origem = arquivos[conta]
            destino = destinos[conta]
            origem.rename(destino)
            renomeados.append((origem, destino))
    except OSError as erro:
        falhas_rollback = []
        for origem, destino in reversed(renomeados):
            try:
                destino.rename(origem)
            except OSError as erro_rollback:
                falhas_rollback.append(
                    f"{destino} -> {origem}: {erro_rollback}"
                )

        detalhe = (
            " Falha ao restaurar: " + "; ".join(falhas_rollback)
            if falhas_rollback
            else ""
        )
        raise RuntimeError(
            "A carga Oracle foi confirmada, mas não foi possível marcar "
            f"os relatórios como processados.{detalhe}"
        ) from erro

    for conta in CONTAS:
        print(f"Relatório {conta} marcado como processado: {destinos[conta]}")


def executar_pipeline(modo: str, resumo: dict) -> int:
    """Baixa e carrega os relatórios PJEU e ACM e limpa cópias temporárias."""
    pasta_entrada = None
    concluido = False

    try:
        resumo["etapa"] = "Bloqueio e preparação"
        with bloquear_execucao():
            pasta_destino = Path(
                os.getenv("PASTA_DESTINO")
                or r"\\10.1.10.100\arquivos\registrossitef"
            )
            pasta_destino.mkdir(parents=True, exist_ok=True)
            pasta_downloads = Path(
                os.getenv("DIRETORIO_DOWNLOADS")
                or os.path.join(os.path.expanduser("~"), "Downloads")
            )
            pasta_downloads.mkdir(parents=True, exist_ok=True)
            pasta_entrada = Path(
                tempfile.mkdtemp(prefix=".sitef_run_", dir=str(pasta_downloads))
            )
            # A pasta por execução permite preservar entradas e erros para diagnóstico.
            resumo["pasta_temporaria"] = str(pasta_entrada)
            manifesto_downloads = pasta_entrada / "downloads.txt"

            ambiente_app = os.environ.copy()
            ambiente_app["PASTA_DESTINO"] = str(pasta_destino)
            ambiente_app["SITEF_MANIFEST_DOWNLOADS"] = str(manifesto_downloads)
            arquivo_erro_app = pasta_entrada / "erro_app.txt"
            ambiente_app["SITEF_ERRO_APP"] = str(arquivo_erro_app)
            if modo == "1":
                ambiente_app["SITEF_DATA_RELATORIO"] = resumo["periodo"]
            resumo["etapa"] = "Login e download dos relatórios SiTef"
            resultado_app = subprocess.run(
                [
                    sys.executable,
                    "-m",
                    "automacao_sitef.app",
                    modo,
                ],
                cwd=PASTA_PROJETO,
                env=ambiente_app,
                check=False,
            )
            if resultado_app.returncode != 0:
                # O app registra cada download concluído antes de retornar com erro.
                registrar_downloads_parciais(manifesto_downloads, resumo)
                if arquivo_erro_app.is_file():
                    detalhe = arquivo_erro_app.read_text(
                        encoding="utf-8",
                        errors="replace",
                    ).strip()
                else:
                    detalhe = "O aplicativo não registrou o detalhe da falha."
                resumo["erro"] = resumir_erro(
                    f"{detalhe} (código {resultado_app.returncode})"
                )
                print(
                    f"A automação SiTef falhou (código {resultado_app.returncode})."
                )
                return resultado_app.returncode

            resumo["etapa"] = "Validação e cópia dos downloads"
            arquivos_arquivados = copiar_downloads_manifestados(
                manifesto_downloads,
                pasta_destino,
                pasta_entrada,
            )
            for conta, arquivo in arquivos_arquivados.items():
                resumo["arquivos"][conta] = arquivo.name
                resumo["downloads"][conta] = "Baixado e arquivado"

            # Cada conta confirma sua carga separadamente; o MERGE protege reexecuções.
            for conta in CONTAS:
                carga = resumo["cargas"][conta]
                arquivos_conta = list(
                    (pasta_entrada / conta).glob(
                        "*TRANSACOES_DETALHES*.xlsx"
                    )
                )
                if len(arquivos_conta) != 1:
                    raise RuntimeError(
                        f"Era esperado exatamente um relatório {conta} "
                        "para processar."
                    )

                resumo["etapa"] = f"Transformação do relatório {conta}"
                carga["status"] = "Transformando relatório"
                relatorio = transformar_arquivo(str(arquivos_conta[0]))
                linhas = linhas_para_oracle(relatorio)
                carga["linhas"] = len(linhas)

                resumo["etapa"] = (
                    f"Gravação do relatório {conta} no Oracle de produção"
                )
                carga["status"] = "Enviando para o Oracle"
                inseridas = inserir_transacoes(linhas, conta)
                ignoradas = len(linhas) - inseridas
                carga["inseridas"] = inseridas
                carga["ignoradas"] = ignoradas
                carga["status"] = (
                    "Commit confirmado"
                    if linhas
                    else "Sem linhas para enviar"
                )
                print(
                    f"{conta}: {inseridas} transações inseridas e "
                    f"{ignoradas} já existentes no Oracle de produção."
                )

            # Só marca os arquivos depois que PJEU e ACM concluíram suas cargas.
            resumo["etapa"] = "Marcação dos relatórios processados"
            marcar_relatorios_processados(arquivos_arquivados)
            concluido = True
            print("As cargas PJEU e ACM no Oracle de produção foram concluídas.")
            return 0
    finally:
        if concluido:
            resumo["etapa"] = "Limpeza de arquivos temporários"
            pastas_temporarias = (pasta_entrada,)
            falhas_limpeza = []
            for pasta in pastas_temporarias:
                if pasta is None or not pasta.exists():
                    continue
                try:
                    shutil.rmtree(pasta)
                except OSError as erro:
                    falhas_limpeza.append(f"{pasta}: {erro}")
            if falhas_limpeza:
                raise RuntimeError(
                    "Pipeline concluído, mas não foi possível limpar as "
                    f"pastas temporárias: {'; '.join(falhas_limpeza)}"
                )
            resumo["pasta_temporaria"] = None
            print("Cópias de processamento temporárias removidas.")
        else:
            # Mantém entradas e manifesto quando há falha para permitir investigação.
            if pasta_entrada is not None:
                print(f"Entradas preservadas para análise: {pasta_entrada}")


def main() -> int:
    """Lê o modo pela linha de comando e inicia o pipeline."""
    parser = argparse.ArgumentParser(
        description="Baixa o relatório PJEU e grava as transações no Oracle."
    )
    parser.add_argument("modo", nargs="?", choices=("1", "2"), default="1")
    argumentos = parser.parse_args()
    inicio = datetime.now().astimezone()
    periodo = (
        (inicio.date() - timedelta(days=1)).strftime("%d/%m/%Y")
        if argumentos.modo == "1"
        else "Relatório já disponível (modo 2)"
    )
    # Inicializa o resumo como falha para produzir uma notificação mesmo em exceções.
    resumo = {
        "inicio": inicio,
        "fim": inicio,
        "modo": argumentos.modo,
        "periodo": periodo,
        "etapa": "Inicialização",
        "status": "FALHA",
        "downloads": {conta: "Não concluído" for conta in CONTAS},
        "arquivos": {},
        "cargas": {
            conta: {
                "status": "Não iniciada",
                "linhas": 0,
                "inseridas": None,
                "ignoradas": None,
            }
            for conta in CONTAS
        },
        "erro": None,
        "pasta_temporaria": None,
    }

    codigo = 1
    try:
        codigo = executar_pipeline(argumentos.modo, resumo)
        resumo["status"] = "SUCESSO" if codigo == 0 else "FALHA"
    except Exception as erro:
        resumo["status"] = "FALHA"
        resumo["erro"] = resumir_erro(f"{type(erro).__name__}: {erro}")
        print(f"Falha na etapa '{resumo['etapa']}': {erro}", file=sys.stderr)
        traceback.print_exc()
        codigo = 1
    finally:
        resumo["fim"] = datetime.now().astimezone()
        # A notificação é enviada após registrar resultado e horário final.
        if enviar_mensagem(formatar_relatorio_execucao(resumo)) != 0:
            print(
                "Não foi possível enviar o relatório final pelo Telegram.",
                file=sys.stderr,
            )

    return codigo


if __name__ == "__main__":
    raise SystemExit(main())
