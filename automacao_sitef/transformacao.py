# from datetime import datetime  # Import desativado; pandas converte as datas dos relatórios.
import os  # Exibe o nome da planilha SiTef nos logs de processamento.
import unicodedata  # Normaliza cabeçalhos do XLSX antes de validar o layout SiTef.

import numpy as np  # Trata campos condicionais, como cartão em transações PIX.
import pandas as pd  # Lê XLSX/CSV SiTef e monta as colunas usadas na carga Oracle.


# --- FUNÇÕES DE PROTEÇÃO DE LAYOUT ---
def normalizar_texto(texto):
    """Uniformiza cabeçalhos do relatório para validar o layout sem diferenças de acento."""
    if not isinstance(texto, str):
        return str(texto)
    texto = unicodedata.normalize("NFKD", texto)
    texto = "".join(c for c in texto if not unicodedata.combining(c))
    return texto.strip().lower()


def encontrar_linha_cabecalho(caminho_arquivo):
    """Encontra o cabeçalho SiTef, que pode vir após linhas introdutórias do arquivo."""
    if caminho_arquivo.lower().endswith(".csv"):
        df_temp = pd.read_csv(caminho_arquivo, sep=";", header=None, nrows=25, encoding="latin1")
    else:
        df_temp = pd.read_excel(caminho_arquivo, header=None, nrows=25)

    for idx, row in df_temp.iterrows():
        valores_norm = [normalizar_texto(val) for val in row.values]
        if "data" in valores_norm and "nsu" in valores_norm:
            return idx
    raise ValueError(
        "LAYOUT ALTERADO: 'Data' e 'NSU' não encontrados nas primeiras 25 linhas."
    )


def transformar_arquivo(arquivo_origem: str) -> pd.DataFrame:
    """Valida o layout e mapeia colunas do XLSX/CSV SiTef para o formato Oracle comum."""
    print(f"\n=== Processando: {os.path.basename(arquivo_origem)} ===")

    linha_cabecalho = encontrar_linha_cabecalho(arquivo_origem)
    print(f"Cabeçalho na linha: {linha_cabecalho + 1}")

    if arquivo_origem.lower().endswith(".csv"):
        df_origem = pd.read_csv(
            arquivo_origem, sep=";", skiprows=linha_cabecalho, dtype=str, encoding="latin1"
        )
    else:
        df_origem = pd.read_excel(arquivo_origem, skiprows=linha_cabecalho, dtype=str)

    df_origem.columns = [normalizar_texto(c) for c in df_origem.columns]

    colunas_obrigatorias = [
        "data", "codigo loja", "descricao loja", "cartao", "pdv", "nsu",
        "valor", "rede", "tipo produto", "nr. parcelas",
        "estado transacao", "cupom fiscal",
    ]
    faltantes = [c for c in colunas_obrigatorias if c not in df_origem.columns]
    if faltantes:
        raise KeyError(
            f"ALERTA DE LAYOUT: Faltam {faltantes} em {os.path.basename(arquivo_origem)}.\n"
            f"Colunas atuais: {df_origem.columns.tolist()}"
        )

    df_origem = df_origem.dropna(subset=["data"]).copy()

    # --- TRANSFORMAÇÃO ---
    df_destino = pd.DataFrame()

    # Datas inválidas são removidas para não enviar registros sem chave temporal ao Oracle.
    df_destino["DATAHORAMOV"] = pd.to_datetime(df_origem["data"], dayfirst=True, errors="coerce")
    validos = df_destino["DATAHORAMOV"].notna()
    df_origem = df_origem[validos].copy()
    df_destino = df_destino[validos].copy()

    df_destino["CODIGOLOJA"] = df_origem["codigo loja"]

    # Transações PIX não possuem número de cartão no relatório de origem.
    is_pix = df_origem["tipo produto"].astype(str).str.upper().str.contains("PIX", na=False)
    df_destino["CARTAO"] = np.where(is_pix, None, df_origem["cartao"])

    df_destino["PDV"] = df_origem["pdv"]
    df_destino["NSU"] = df_origem["nsu"]
    df_destino["NSUHOST"] = None

    valores_limpos = df_origem["valor"].astype(str).str.strip()
    tem_virgula = valores_limpos.str.contains(",", na=False)
    # Converte valores no formato brasileiro (1.234,56) para o padrão numérico.
    valores_limpos = np.where(
        tem_virgula,
        valores_limpos.str.replace(".", "", regex=False).str.replace(",", ".", regex=False),
        valores_limpos,
    )
    df_destino["VALOR"] = pd.to_numeric(valores_limpos, errors="coerce")

    # Campos não fornecidos pelo relatório ficam nulos; a trigger Oracle preenche DATAINSERCAO.
    df_destino["VALORSAQUE"] = None
    df_destino["REDE"] = df_origem["rede"]
    df_destino["TIPOPRODUTO"] = df_origem["tipo produto"]
    df_destino["AUTORIZACAO"] = None
    df_destino["ESTABELECIMENTO"] = None
    df_destino["MODODEENTRADA"] = None
    df_destino["DATAFISCAL"] = None
    df_destino["PRODUTO"] = None
    df_destino["DESCRITIVOTRANSACAO"] = None
    df_destino["NUMEROPARCELAS"] = df_origem["nr. parcelas"]
    df_destino["ESTADOTRANSACAO"] = df_origem["estado transacao"]
    df_destino["CUPOMFISCAL"] = df_origem["cupom fiscal"]
    df_destino["PSP"] = None
    df_destino["ORIGEMDATRANSACAO"] = None
    df_destino["TIPOPAGAMENTOCD"] = None
    df_destino["FORMAPAGAMENTOCD"] = None
    df_destino["BANDEIRACD"] = None
    df_destino["CONCILIACAO"] = None
    df_destino["DESCRICAOLOJA"] = df_origem["descricao loja"]
    df_destino["CODCLIENTE"] = None
    df_destino["TERMINALLOGICA"] = None
    #df_destino["DATAINSERCAO"] = datetime.now()

    return df_destino