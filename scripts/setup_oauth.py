"""Ejecutar UNA SOLA VEZ en tu ordenador para obtener el refresh_token.

    pip install google-auth-oauthlib
    python scripts/setup_oauth.py client_secret.json
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from google_auth_oauthlib.flow import InstalledAppFlow

SCOPES = ["https://www.googleapis.com/auth/youtube.upload", "https://www.googleapis.com/auth/youtube",
          "https://www.googleapis.com/auth/yt-analytics.readonly", "https://www.googleapis.com/auth/yt-analytics-monetary.readonly"]


def main() -> int:
    parser = argparse.ArgumentParser(description="Obtiene el refresh_token de YouTube")
    parser.add_argument("client_file", nargs="?", default="client_secret.json",
                        help="JSON del cliente OAuth 'App de escritorio' descargado de Google Cloud")
    path = Path(parser.parse_args().client_file)
    if not path.exists():
        print(f"No encuentro {path}. Descárgalo de Google Cloud > Credenciales > tu ID de cliente OAuth.")
        return 1
    client = json.loads(path.read_text(encoding="utf-8")).get("installed")
    if not client:
        print("Ese JSON no es de tipo 'App de escritorio'. Crea un cliente OAuth nuevo de ese tipo.")
        return 1

    print("Se abrirá el navegador. Elige la cuenta y, si te pregunta, el CANAL donde quieres subir los vídeos.")
    print("Si sale 'Google no ha verificado esta aplicación': Configuración avanzada > Ir a la app. Es la tuya.\n")
    flow = InstalledAppFlow.from_client_secrets_file(str(path), SCOPES)
    # 'offline' + 'consent' obligan a Google a entregar siempre un refresh_token.
    credentials = flow.run_local_server(port=0, access_type="offline", prompt="consent")
    if not credentials.refresh_token:
        print("Google no ha devuelto refresh_token. Quita el acceso en myaccount.google.com/permissions y repite.")
        return 1

    print("\nCrea estos tres secretos en tu repositorio de GitHub:")
    print("Settings > Secrets and variables > Actions > New repository secret\n")
    for name, value in (("YOUTUBE_CLIENT_ID", client["client_id"]),
                        ("YOUTUBE_CLIENT_SECRET", client["client_secret"]),
                        ("YOUTUBE_REFRESH_TOKEN", credentials.refresh_token)):
        print(f"{name}\n{value}\n")
    print(f"Quien tenga estos valores puede subir vídeos a tu canal: no los compartas. Al terminar, borra {path}.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
