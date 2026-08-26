import requests
import msal
from config.settings import settings

class M365Mailer:
    def __init__(self):
        self.tenant_id = settings.M365_TENANT_ID
        self.client_id = settings.M365_CLIENT_ID
        self.client_secret = settings.M365_CLIENT_SECRET
        self.sender_email = settings.M365_SENDER_EMAIL
        self.authority = f"https://login.microsoftonline.com/{self.tenant_id}"
        self.scope = ["https://graph.microsoft.com/.default"]

    def _obtener_token_acceso(self) -> str:
        """Obtiene el token Bearer usando MSAL (Client Credentials Flow)."""
        app = msal.ConfidentialClientApplication(
            self.client_id,
            authority=self.authority,
            client_credential=self.client_secret
        )
        result = app.acquire_token_for_client(scopes=self.scope)
        if "access_token" in result:
            return result["access_token"]
        else:
            raise Exception(f"Error autenticando en M365/Azure: {result.get('error_description')}")

    def _enviar_a_destinatario(self, token: str, destinatario: str, asunto: str, cuerpo_html: str) -> bool:
        """Envía un correo individual a un único destinatario."""
        url = f"https://graph.microsoft.com/v1.0/users/{self.sender_email}/sendMail"
        headers = {
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json"
        }
        payload = {
            "message": {
                "subject": asunto,
                "body": {"contentType": "HTML", "content": cuerpo_html},
                "toRecipients": [{"emailAddress": {"address": destinatario}}]
            },
            "saveToSentItems": "false"
        }
        response = requests.post(url, headers=headers, json=payload)
        if response.status_code == 202:
            return True
        else:
            print(f"Error enviando a {destinatario} ({response.status_code}): {response.text}")
            return False

    def enviar_newsletter_html(self, destinatarios: list, asunto: str, cuerpo_html: str) -> bool:
        """
        Envía el newsletter individualmente a cada destinatario (Ley 1581).
        Cada receptor solo ve su propio correo en el campo To.
        El token M365 se obtiene una sola vez y se reutiliza para todo el loop.
        """
        if not destinatarios:
            print("No hay destinatarios configurados.")
            return False

        # Obtener token una sola vez para todos los envíos
        token = self._obtener_token_acceso()

        exitosos = 0
        fallidos = 0
        for email in destinatarios:
            if self._enviar_a_destinatario(token, email, asunto, cuerpo_html):
                exitosos += 1
            else:
                fallidos += 1

        print(f"Newsletter despachado: {exitosos} enviados, {fallidos} fallidos.")
        return fallidos == 0

