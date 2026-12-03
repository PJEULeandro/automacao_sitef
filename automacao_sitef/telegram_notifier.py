import argparse
import json
import os
import sys
from datetime import datetime
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from dotenv import load_dotenv


PASTA_PROJETO = Path(__file__).resolve().parents[1]
load_dotenv(PASTA_PROJETO / ".env")


def enviar_mensagem(mensagem: str) -> int:
    """Envia uma mensagem ao Telegram e retorna 0 em sucesso ou configuração desativada."""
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
    """Converte o status final em uma mensagem padrão e envia pelo Telegram."""
    mensagens = {
        "success": "✅ Automação SiTef concluída com sucesso.",
        "failure": "❌ A automação SiTef falhou. Consulte o log local.",
    }
    if status not in mensagens:
        raise ValueError(f"Status de notificação inválido: {status}")
    return enviar_mensagem(mensagens[status])


def main() -> int:
    """Lê o status informado na linha de comando e envia a notificação correspondente."""
    parser = argparse.ArgumentParser(description="Envia o status da automação SiTef.")
    parser.add_argument("status", choices=("success", "failure"))
    argumentos = parser.parse_args()
    return enviar_notificacao(argumentos.status)


if __name__ == "__main__":
    raise SystemExit(main())
