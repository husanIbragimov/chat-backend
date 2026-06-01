import random
import string
from email.message import EmailMessage

import aiosmtplib

from app.core.config import settings
from app.core.redis import get_redis


def _generate_otp(length: int = 6) -> str:
    return "".join(random.choices(string.digits, k=length))


async def send_otp(email: str) -> None:
    code = _generate_otp()
    r = await get_redis()
    await r.setex(f"otp:{email}", settings.OTP_EXPIRE_SECONDS, code)

    msg = EmailMessage()
    msg["From"] = settings.MAIL_FROM
    msg["To"] = email
    msg["Subject"] = f"{settings.PROJECT_NAME} — verification code"
    msg.set_content(f"Your verification code is: {code}\nExpires in {settings.OTP_EXPIRE_SECONDS // 60} minutes.")

    await aiosmtplib.send(
        msg,
        hostname=settings.SMTP_HOST,
        port=settings.SMTP_PORT,
        username=settings.SMTP_USER,
        password=settings.SMTP_PASSWORD,
        start_tls=True,
    )


async def verify_otp(email: str, code: str) -> bool:
    r = await get_redis()
    key = f"otp:{email}"
    stored = await r.get(key)
    if stored and stored == code:
        await r.delete(key)
        return True
    return False
