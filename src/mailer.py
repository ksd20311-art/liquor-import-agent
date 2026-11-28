"""월간 알림 메일 발송(Gmail SMTP, 앱 비밀번호). 설정: MAIL_USER, MAIL_APP_PASSWORD."""
import os
import smtplib
import ssl
from email.message import EmailMessage
from email.utils import formataddr

SENDER_NAME = "수입 주류 원가 알림"


def configured(env: dict = None) -> bool:
    env = env if env is not None else os.environ
    return bool(env.get("MAIL_USER") and env.get("MAIL_APP_PASSWORD"))


def build_message(to: str, subject: str, body: str, sender: str, attachment: bytes = None, attachment_name: str = "") -> EmailMessage:
    msg = EmailMessage()
    msg["From"] = formataddr((SENDER_NAME, sender))
    msg["To"] = to
    msg["Subject"] = subject
    msg.set_content(body)
    if attachment:
        msg.add_attachment(attachment, maintype="application", subtype="pdf", filename=attachment_name)
    return msg


def send(msg: EmailMessage, env: dict = None):
    env = env if env is not None else os.environ
    ctx = ssl.create_default_context()
    with smtplib.SMTP_SSL("smtp.gmail.com", 465, context=ctx, timeout=30) as s:
        s.login(env["MAIL_USER"], env["MAIL_APP_PASSWORD"].replace(" ", ""))  # 앱 비밀번호는 띄어 써서 보여 주므로 공백 제거
        s.send_message(msg)
