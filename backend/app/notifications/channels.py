"""通知通道实现：SMTP 邮件、通用 Webhook、短信适配接口。

- 未配置时返回 UNCONFIGURED，绝不伪造发送成功。
- Webhook 防 SSRF：仅 http/https，禁止内网地址，限时。
"""
from __future__ import annotations

import ipaddress
import socket
from dataclasses import dataclass
from urllib.parse import urlparse

import httpx
import aiosmtplib
from email.message import EmailMessage

from app.core.config import get_settings
from app.core.logging import get_logger

log = get_logger("notifications.channel")


@dataclass
class SendOutcome:
    outcome: str  # sent | failed | unconfigured
    provider_response: str | None = None
    error: str | None = None


class EmailChannel:
    """SMTP 邮件通道。"""

    @property
    def configured(self) -> bool:
        return get_settings().smtp_configured

    async def send(self, recipient: str, subject: str, body: str) -> SendOutcome:
        settings = get_settings()
        if not settings.smtp_configured:
            return SendOutcome(
                outcome="unconfigured",
                error="SMTP 未配置（SMTP_HOST/SMTP_FROM 缺失），邮件未发送",
            )
        msg = EmailMessage()
        msg["From"] = settings.smtp_from
        msg["To"] = recipient
        msg["Subject"] = subject
        msg.set_content(body)
        try:
            await aiosmtplib.send(
                msg,
                hostname=settings.smtp_host,
                port=settings.smtp_port,
                username=settings.smtp_user or None,
                password=settings.smtp_password or None,
                use_tls=settings.smtp_use_ssl,
                timeout=20,
            )
            return SendOutcome(outcome="sent", provider_response=f"SMTP {settings.smtp_host}:{settings.smtp_port} accepted")
        except (aiosmtplib.SMTPException, TimeoutError, OSError) as exc:
            log.warning("email send failed", extra={"ctx": {"error": type(exc).__name__}})
            return SendOutcome(outcome="failed", error=f"SMTP 发送失败: {type(exc).__name__}: {exc}")


def _assert_public_http_url(url: str) -> None:
    """Webhook 防 SSRF：仅 http(s)，解析所有 A/AAAA 记录拒绝内网。"""
    parsed = urlparse(url)
    if parsed.scheme not in ("http", "https"):
        raise ValueError("Webhook 仅支持 http/https 协议")
    host = parsed.hostname
    if not host:
        raise ValueError("Webhook 缺少主机名")
    try:
        infos = socket.getaddrinfo(host, None)
    except socket.gaierror as exc:
        raise ValueError(f"Webhook 主机解析失败: {host}") from exc
    for info in infos:
        ip = ipaddress.ip_address(info[4][0])
        if (
            ip.is_private or ip.is_loopback or ip.is_link_local
            or ip.is_reserved or ip.is_multicast or ip.is_unspecified
        ):
            raise ValueError(f"Webhook 禁止指向内网地址: {ip}")


class WebhookChannel:
    """通用 Webhook 通道（JSON POST）。"""

    async def send(self, recipient: str, subject: str, body: str) -> SendOutcome:
        settings = get_settings()
        try:
            _assert_public_http_url(recipient)
        except ValueError as exc:
            return SendOutcome(outcome="failed", error=f"Webhook 地址校验失败: {exc}")
        try:
            async with httpx.AsyncClient(timeout=settings.webhook_timeout_seconds) as client:
                resp = await client.post(
                    recipient,
                    json={"subject": subject, "content": body},
                )
                if 200 <= resp.status_code < 300:
                    return SendOutcome(
                        outcome="sent",
                        provider_response=f"HTTP {resp.status_code}",
                    )
                return SendOutcome(
                    outcome="failed",
                    error=f"Webhook 返回 HTTP {resp.status_code}",
                    provider_response=resp.text[:300],
                )
        except (httpx.TimeoutException, httpx.TransportError) as exc:
            return SendOutcome(outcome="failed", error=f"Webhook 请求失败: {type(exc).__name__}")


class SmsChannel:
    """短信通道：保留清晰适配接口。未配置供应商时明确标记不可用。"""

    @property
    def configured(self) -> bool:
        # 预留 SMS_PROVIDER/SMS_API_KEY 环境变量，当前实现为占位适配器
        return False

    async def send(self, recipient: str, subject: str, body: str) -> SendOutcome:
        return SendOutcome(
            outcome="unconfigured",
            error="短信通道未配置供应商（SMS_PROVIDER），消息未发送",
        )


EMAIL_CHANNEL = EmailChannel()
WEBHOOK_CHANNEL = WebhookChannel()
SMS_CHANNEL = SmsChannel()


def get_channel(channel: str):
    if channel == "email":
        return EMAIL_CHANNEL
    if channel == "webhook":
        return WEBHOOK_CHANNEL
    if channel == "sms":
        return SMS_CHANNEL
    raise ValueError(f"未知通知渠道: {channel}")
