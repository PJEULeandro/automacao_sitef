import os
from pathlib import Path
from typing import Sequence

import oracledb
from dotenv import load_dotenv


from .chaves import CHAVE_TRANSACAO

#====================================================================
#PASTA DO PROJETO, PARA CARREGAR O .ENV E CONFIGURAR O CLIENTE ORACLE
#====================================================================
PASTA_PROJETO = Path(__file__).resolve().parents[1]
load_dotenv(PASTA_PROJETO / ".env")
#=============================================================================
#COLUNAS DA TABELA PJEU_SITEF_MOV_BAIXADO, NA ORDEM EM QUE DEVEM SER INSERIDAS
#=============================================================================
COLUNAS_TABELA_PJEU = (
    "DATAHORAMOV",
    "CODIGOLOJA",
    "CARTAO",
    "PDV",
    "NSU",
    "NSUHOST",
    "VALOR",
    "VALORSAQUE",
    "REDE",
    "TIPOPRODUTO",
    "AUTORIZACAO",
    "ESTABELECIMENTO",
    "MODODEENTRADA",
    "DATAFISCAL",
    "PRODUTO",
    "DESCRITIVOTRANSACAO",
    "NUMEROPARCELAS",
    "ESTADOTRANSACAO",
    "CUPOMFISCAL",
    "PSP",
    "ORIGEMDATRANSACAO",
    "TIPOPAGAMENTOCD",
    "FORMAPAGAMENTOCD",
    "BANDEIRACD",
    "CONCILIACAO",
    "DESCRICAOLOJA",
    "CODCLIENTE",
    "TERMINALLOGICO",
    "DATAINSERCAO",
)
CHAVE_UNICA_PJEU = CHAVE_TRANSACAO
DESTINOS = {
    "PJEU": "PJEU_SITEF_MOV_BAIXADO",
    "ACM": "PJEU_SITEF_MOV_BAIXADO@ACM",
}

#===========================================================================
#CONECTA AO BANCO DE PRODUÇÃO, USANDO VARIÁVEIS DO .ENV
#===========================================================================
def conectar_banco_producao() -> oracledb.Connection:
    """Abre e retorna uma conexão com o banco Oracle de produção."""
    variaveis = {
        "ORACLE_PROD_USER": os.getenv("ORACLE_PROD_USER", "").strip(),
        "ORACLE_PROD_PASSWORD": os.getenv("ORACLE_PROD_PASSWORD", ""),
        "ORACLE_PROD_DSN": os.getenv("ORACLE_PROD_DSN", "").strip(),
    }
    ausentes = [nome for nome, valor in variaveis.items() if not valor]
    if ausentes:
        raise RuntimeError(
            "Configure no .env as variáveis obrigatórias: "
            + ", ".join(ausentes)
        )

    configuracao = {
        "user": variaveis["ORACLE_PROD_USER"],
        "password": variaveis["ORACLE_PROD_PASSWORD"],
        "dsn": variaveis["ORACLE_PROD_DSN"],
    }

    caminho_cliente = os.getenv("ORACLE_CLIENT_PATH", "").strip()
    if caminho_cliente:
        diretorio_cliente = Path(caminho_cliente)
        if not diretorio_cliente.is_dir():
            raise FileNotFoundError(
                f"ORACLE_CLIENT_PATH não é uma pasta válida: {diretorio_cliente}"
            )
        if oracledb.is_thin_mode():
            oracledb.init_oracle_client(lib_dir=str(diretorio_cliente))

    return oracledb.connect(**configuracao)

def inserir_transacoes(
    linhas: Sequence[Sequence[object]],
    conta: str,
) -> int:
    """Insere transações novas no destino da conta, sem duplicar a chave."""
    if conta not in DESTINOS:
        raise ValueError(f"Conta sem destino Oracle configurado: {conta}")
    if not linhas:
        return 0

    indices_chave = tuple(
        COLUNAS_TABELA_PJEU.index(coluna) for coluna in CHAVE_UNICA_PJEU
    )
    for numero_linha, linha in enumerate(linhas, start=1):
        if len(linha) != len(COLUNAS_TABELA_PJEU):
            raise ValueError(
                f"Linha {numero_linha} tem {len(linha)} valores; "
                f"eram esperados {len(COLUNAS_TABELA_PJEU)}."
            )
        for indice, coluna in zip(indices_chave, CHAVE_UNICA_PJEU):
            valor = linha[indice]
            if valor is None or (
                isinstance(valor, str) and not valor.strip()
            ):
                raise ValueError(
                    f"Linha {numero_linha} sem valor para a chave {coluna}; "
                    "a carga foi interrompida para evitar duplicidades."
                )

    colunas = ", ".join(COLUNAS_TABELA_PJEU)
    colunas_origem = ", ".join(
        f":{indice} AS {coluna}"
        for indice, coluna in enumerate(COLUNAS_TABELA_PJEU, start=1)
    )
    condicao_chave = " AND ".join(
        f"destino.{coluna} = origem.{coluna}"
        for coluna in CHAVE_UNICA_PJEU
    )
    valores_origem = ", ".join(
        f"origem.{coluna}" for coluna in COLUNAS_TABELA_PJEU
    )
    destino = DESTINOS[conta]
    comando = f"""
        MERGE INTO {destino} destino
        USING (SELECT {colunas_origem} FROM dual) origem
        ON ({condicao_chave})
        WHEN NOT MATCHED THEN
            INSERT ({colunas})
            VALUES ({valores_origem})
    """

    conexao = conectar_banco_producao()
    transacao_confirmada = False
    inseridas = 0
    try:
        cursor = conexao.cursor()
        try:
            cursor.executemany(comando, linhas)
            inseridas = cursor.rowcount

            if not 0 <= inseridas <= len(linhas):
                raise RuntimeError(
                    f"Contagem inválida retornada pelo Oracle: {inseridas}."
                )
        finally:
            cursor.close()
        conexao.commit()
        transacao_confirmada = True
    finally:
        try:
            if not transacao_confirmada:
                conexao.rollback()
        finally:
            conexao.close()

    return inseridas


def inserir_transacoes_pjeu(
    linhas: Sequence[Sequence[object]],
) -> int:
    """Mantém compatibilidade com chamadas existentes para a carga PJEU."""
    return inserir_transacoes(linhas, "PJEU")


#=================================================================================
#TESTA A CONEXÃO COM O BANCO DE PRODUÇÃO, EXECUTANDO UM SELECT SEM RETORNAR REGISTROS
#=================================================================================
def testar_conexao() -> None:
    """Executa o SELECT solicitado sem buscar nem exibir registros."""
    conexao = conectar_banco_producao()
    try:
        cursor = conexao.cursor()
        try:
            cursor.execute("SELECT * FROM PJEU_SITEF_MOV_BAIXADO")
        finally:
            cursor.close()
    finally:
        conexao.close()

    print("SELECT executado com sucesso; nenhum registro foi exibido.")


if __name__ == "__main__":
    testar_conexao()
