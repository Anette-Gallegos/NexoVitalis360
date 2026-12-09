import base64
import json
import re
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from django.conf import settings

from apps.citas.constants import Canal
from apps.citas.integraciones import NotificadorPorDefecto


class NotificadorTwilio(NotificadorPorDefecto):
    def consultar(self, sid):
        if not re.fullmatch(r"(SM|MM)[a-fA-F0-9]{32}", sid):
            raise ValueError("Identificador de mensaje inválido.")
        return self._solicitar(f"Messages/{sid}.json")["status"]

    def _solicitar(self, ruta, datos=None):
        sid, token = settings.TWILIO_ACCOUNT_SID, settings.TWILIO_AUTH_TOKEN
        if not re.fullmatch(r"AC[a-fA-F0-9]{32}", sid) or not token:
            raise ValueError("La cuenta Twilio requiere credenciales válidas.")
        credencial = base64.b64encode(f"{sid}:{token}".encode()).decode()
        solicitud = Request(
            f"https://api.twilio.com/2010-04-01/Accounts/{sid}/{ruta}",
            data=urlencode(datos).encode() if datos else None,
            headers={"Authorization": f"Basic {credencial}"},
        )
        with urlopen(solicitud, timeout=8) as respuesta:
            return json.load(respuesta)

    def enviar(self, *, canal, destinatario, asunto, cuerpo):
        if canal == Canal.EMAIL:
            return super().enviar(canal=canal, destinatario=destinatario, asunto=asunto, cuerpo=cuerpo)
        remitente = settings.TWILIO_WHATSAPP_FROM if canal == Canal.WHATSAPP else settings.TWILIO_SMS_FROM
        if not remitente:
            raise ValueError("El canal requiere un número remitente configurado.")
        destino = re.sub(r"[\s()-]", "", destinatario)
        if not destino.startswith("+"):
            destino = "+51" + destino
        if not re.fullmatch(r"\+[1-9]\d{7,14}", destino):
            raise ValueError("El destinatario requiere un teléfono válido.")
        prefijo = "whatsapp:" if canal == Canal.WHATSAPP else ""
        datos = {
            "To": prefijo + destino,
            "From": prefijo + remitente.removeprefix(prefijo),
            "Body": f"{asunto}\n{cuerpo}",
        }
        if canal == Canal.WHATSAPP and settings.TWILIO_WHATSAPP_CONTENT_SID:
            datos.pop("Body")
            datos.update(
                ContentSid=settings.TWILIO_WHATSAPP_CONTENT_SID,
                ContentVariables=json.dumps({"1": asunto, "2": cuerpo.replace("\n", " ")}),
            )
        resultado = self._solicitar("Messages.json", datos)
        if resultado.get("status") in ("failed", "undelivered", "canceled") or not resultado.get("sid"):
            raise ValueError("El proveedor rechazó el mensaje.")
        return resultado["sid"]
