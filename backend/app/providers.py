import smtplib
import ssl
from email.message import EmailMessage

import httpx

from .db import settings


class DeliveryError(Exception):
    def __init__(self, message, *, retry=False, uncertain=False, delay=0):
        super().__init__(message)
        self.retry, self.uncertain, self.delay = retry, uncertain, delay


def post(url, headers, payload):
    try:
        response = httpx.post(url, headers=headers, json=payload, timeout=12)
    except (httpx.ConnectError, httpx.ConnectTimeout):
        raise DeliveryError("Provider unavailable", retry=True) from None
    except httpx.RequestError:
        raise DeliveryError("Provider acceptance could not be confirmed", uncertain=True) from None
    if response.status_code == 429:
        retry_after = response.headers.get("retry-after", "")
        raise DeliveryError("Provider rate limit", retry=True,
                            delay=min(int(retry_after[:8]), 86400) if retry_after.isdecimal() else 60)
    if response.is_server_error:
        raise DeliveryError(f"Provider returned HTTP {response.status_code}", uncertain=True)
    if response.is_error:
        raise DeliveryError(f"Provider rejected the request (HTTP {response.status_code})")
    try:
        return response.json()
    except ValueError:
        raise DeliveryError("Provider response could not be read", uncertain=True) from None


def deliver(notification, member, template):
    channel = notification.channel
    if settings.demo_mode:
        return "simulated", f"demo-{notification.id}"
    fields = notification.variables
    if channel == "whatsapp":
        if not all((settings.whatsapp_api_version, settings.whatsapp_token,
                    settings.whatsapp_phone_id, template.provider_template)):
            raise DeliveryError("Configure WhatsApp and an approved template")
        params = [{"type": "text", "text": fields.get(key, "")} for key in template.variables]
        definition = {"name": template.provider_template, "language": {"code": template.language}}
        if params:
            definition["components"] = [{"type": "body", "parameters": params}]
        response = post(
            f"https://graph.facebook.com/{settings.whatsapp_api_version}/{settings.whatsapp_phone_id}/messages",
            {"Authorization": f"Bearer {settings.whatsapp_token}"},
            {"messaging_product": "whatsapp", "to": (member.whatsapp or member.phone).lstrip("+"),
             "type": "template", "template": definition},
        )
        try:
            return "accepted", response["messages"][0]["id"]
        except (KeyError, IndexError, TypeError):
            raise DeliveryError("WhatsApp acceptance could not be confirmed", uncertain=True) from None
    if channel == "sms":
        if not settings.msg91_key or not template.provider_template:
            raise DeliveryError("Configure MSG91 and a flow template")
        variables = {}
        for mapping in template.variables:
            target, separator, source = mapping.partition("=")
            variables[target] = fields.get(source if separator else target, "")
        response = post("https://control.msg91.com/api/v5/flow", {"authkey": settings.msg91_key},
                        {"template_id": template.provider_template,
                         "recipients": [{"mobiles": member.phone.lstrip("+"),
                                         **variables}]})
        if response.get("type") != "success":
            raise DeliveryError("MSG91 rejected the flow request")
        return "accepted", str(response.get("message", ""))[:200] or None
    if not settings.smtp_host or not settings.smtp_from:
        raise DeliveryError("Configure SMTP host and sender")
    message = EmailMessage()
    message["From"] = settings.smtp_from
    message["To"] = member.email
    message["Subject"] = f"{fields['gym_name']} | {notification.event.title()}"
    message.set_content(notification.body)
    try:
        with smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=12) as client:
            client.starttls(context=ssl.create_default_context())
            if settings.smtp_user:
                client.login(settings.smtp_user, settings.smtp_password)
            client.send_message(message)
    except smtplib.SMTPResponseException as exc:
        raise DeliveryError(f"SMTP returned {exc.smtp_code}", retry=400 <= exc.smtp_code < 500) from None
    except OSError:
        raise DeliveryError("SMTP acceptance could not be confirmed", uncertain=True) from None
    return "accepted", None
