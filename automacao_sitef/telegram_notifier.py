import argparse  # Permite enviar pelo terminal o status final da automação SiTef.
import json  # Monta o corpo JSON e interpreta a confirmação da API do Telegram.
import os  # Lê do .env o token do bot e o chat que recebe os relatórios.
import sys  # Exibe erros de envio do resumo no fluxo padrão de erro.
from datetime import datetime  # Acrescenta data e hora às notificações da execução.
from pathlib import Path  # Localiza o .env com as credenciais do bot do projeto.
from urllib.error import HTTPError, URLError  # Identifica falhas HTTP ou de rede no Telegram.
from urllib.request import Request, urlopen  # Envia o resumo da execução à API do Telegram.

from dotenv import load_dotenv  # Carrega token e chat ID definidos no .env do projeto.


PASTA_PROJETO = Path(__file__).resolve().parents[1]
load_dotenv(PASTA_PROJETO / ".env")


def enviar_mensagem(mensagem: str) -> int:
    """Envia um aviso da automação ao Telegram; retorna código de sucesso ou falha."""
    token = os.getenv("TELEGRAM_BOT_TOKEN", "").strip()
    chat_id = os.getenv("TELEGRAM_CHAT_ID", "").strip()

    if not token and not chat_id:
        print("Notificações do Telegram desativadas: configuração não fornecida.")
        return 0
    if not token or not chat_id:
        print(
            "Configure TELEGRAM_BOT_TOKEN e TELEGRAM_CHAT_ID no arquivo .env.",
            file=sys.stderr,
        )
        return 2

    if not mensagem.strip():
        print("A mensagem do Telegram não pode estar vazia.", file=sys.stderr)
        return 2

    horario = datetime.now().astimezone().strftime("%d/%m/%Y %H:%M:%S")
    texto = f"{mensagem.strip()} ({horario})"

    dados = json.dumps(
        {"chat_id": chat_id, "text": texto},
        ensure_ascii=False,
    ).encode("utf-8")
    requisicao = Request(
        f"https://api.telegram.org/bot{token}/sendMessage",
        data=dados,
        headers={"Content-Type": "application/json"},
        method="POST",
    )

    try:
        with urlopen(requisicao, timeout=15) as resposta:
            resultado = json.loads(resposta.read().decode("utf-8"))
    except HTTPError as erro:
        print(
            f"Falha ao enviar notificação: Telegram respondeu HTTP {erro.code}.",
            file=sys.stderr,
        )
        return 2
    except (URLError, TimeoutError, UnicodeDecodeError, json.JSONDecodeError):
        print("Falha ao conectar ou interpretar a resposta do Telegram.", file=sys.stderr)
        return 2

    if not isinstance(resultado, dict) or resultado.get("ok") is not True:
        print("O Telegram não confirmou o envio da notificação.", file=sys.stderr)
        return 2

    print("Notificação do Telegram enviada.")
    return 0


def enviar_notificacao(status: str) -> int:
    """Converte sucesso/falha do pipeline em uma mensagem padrão do Telegram."""
    mensagens = {
        "success": "✅ Automação SiTef concluída com sucesso.",
        "failure": "❌ A automação SiTef falhou. Consulte o log local.",
    }
    if status not in mensagens:
        raise ValueError(f"Status de notificação inválido: {status}")
    return enviar_mensagem(mensagens[status])


def main() -> int:
    """Permite enviar manualmente uma notificação de teste pelo terminal."""
    parser = argparse.ArgumentParser(description="Envia o status da automação SiTef.")
    parser.add_argument("status", choices=("success", "failure"))
    argumentos = parser.parse_args()
    return enviar_notificacao(argumentos.status)


if __name__ == "__main__":
    raise SystemExit(main())
