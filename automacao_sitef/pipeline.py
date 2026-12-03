import argparse
from contextlib import contextmanager
from decimal import Decimal
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
from typing import Generator

from dotenv import load_dotenv
from filelock import FileLock, Timeout
import pandas as pd

from .conector import (
    CHAVE_UNICA_PJEU,
    COLUNAS_TABELA_PJEU,
    inserir_transacoes_pjeu,
)
from .transformacao import transformar_arquivo


PASTA_PROJETO = Path(__file__).resolve().parents[1]
load_dotenv(PASTA_PROJETO / ".env")

CONTAS = ("PJEU", "ACM")


@contextmanager
def bloquear_execucao() -> Generator[None, None, None]:
    """Garante que apenas uma execução do pipeline rode por vez em cada sistema."""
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
    """Valida e converte o relatório PJEU em tuplas na ordem das colunas Oracle."""
    colunas_transformadas = tuple(
        "TERMINALLOGICA" if coluna == "TERMINALLOGICO" else coluna
        for coluna in COLUNAS_TABELA_PJEU
    )
    if tuple(df.columns) != colunas_transformadas:
        raise RuntimeError(
            "As colunas transformadas não correspondem à tabela "
            "PJEU_SITEF_MOV_BAIXADO."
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
    """Valida os downloads registrados e copia PJEU e ACM para pastas temporárias."""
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

    for conta, arquivo in arquivos_por_conta.items():
        pasta_conta = pasta_entrada / conta
        pasta_conta.mkdir(parents=True, exist_ok=True)
        shutil.copy2(arquivo, pasta_conta / arquivo.name)

    return arquivos_por_conta


def validar_destinos_relatorios(arquivos: dict[str, Path]) -> dict[str, Path]:
    """Confere os relatórios e calcula nomes ._xlsx sem sobrescrever marcadores existentes."""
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
    """Renomeia os relatórios para ._xlsx e tenta restaurá-los se houver falha."""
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


def executar_pipeline(modo: str) -> int:
    """Baixa PJEU e ACM, carrega apenas PJEU no Oracle e limpa cópias temporárias."""
    pasta_entrada = None
    concluido = False

    try:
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
            manifesto_downloads = pasta_entrada / "downloads.txt"

            ambiente_app = os.environ.copy()
            ambiente_app["PASTA_DESTINO"] = str(pasta_destino)
            ambiente_app["SITEF_MANIFEST_DOWNLOADS"] = str(manifesto_downloads)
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
                print(
                    f"A automação SiTef falhou (código {resultado_app.returncode})."
                )
                return resultado_app.returncode

            arquivos_arquivados = copiar_downloads_manifestados(
                manifesto_downloads,
                pasta_destino,
                pasta_entrada,
            )
            arquivos_pjeu = list(
                (pasta_entrada / "PJEU").glob("*TRANSACOES_DETALHES*.xlsx")
            )
            if len(arquivos_pjeu) != 1:
                raise RuntimeError(
                    "Era esperado exatamente um relatório PJEU para processar."
                )

            relatorio_pjeu = transformar_arquivo(str(arquivos_pjeu[0]))
            linhas = linhas_para_oracle(relatorio_pjeu)
            inseridas = inserir_transacoes_pjeu(linhas)
            ignoradas = len(linhas) - inseridas
            print(
                f"{inseridas} transações inseridas e {ignoradas} já "
                "existentes ignoradas no Oracle de teste."
            )

            # Temporariamente, os relatórios permanecem com extensão .xlsx.
            # A chamada abaixo pode ser reativada para marcá-los como processados.
            # marcar_relatorios_processados(arquivos_arquivados)
            concluido = True
            print("A carga PJEU no Oracle de teste foi concluída.")
            return 0
    finally:
        if concluido:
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
            print("Cópias de processamento temporárias removidas.")
        else:
            if pasta_entrada is not None:
                print(f"Entradas preservadas para análise: {pasta_entrada}")


def main() -> int:
    """Lê o modo pela linha de comando e inicia o pipeline."""
    parser = argparse.ArgumentParser(
        description="Baixa o relatório PJEU e grava as transações no Oracle."
    )
    parser.add_argument("modo", nargs="?", choices=("1", "2"), default="1")
    argumentos = parser.parse_args()
    return executar_pipeline(argumentos.modo)


if __name__ == "__main__":
    raise SystemExit(main())
