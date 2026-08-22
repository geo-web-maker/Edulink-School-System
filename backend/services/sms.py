import httpx

from ..config import EGOSMS_PASSWORD, EGOSMS_SENDER, EGOSMS_USERNAME


async def send_sms(phone: str, message: str):
    """Send SMS via EgoSMS Uganda. Falls back to console log if unconfigured
    (dev/local), so the OTP flow works with zero external setup."""
    if not EGOSMS_USERNAME or not EGOSMS_PASSWORD:
        print(f"[SMS MOCK] To {phone}: {message}")
        return

    number = phone.replace("+", "").replace(" ", "")
    if number.startswith("0"):
        number = "256" + number[1:]

    async with httpx.AsyncClient() as client:
        r = await client.get(
            "https://www.egosms.co/api/v1/plain/",
            params={
                "username": EGOSMS_USERNAME,
                "password": EGOSMS_PASSWORD,
                "number": number,
                "message": message,
                "sender": EGOSMS_SENDER,
                "priority": "0",
            },
            timeout=10,
        )
        print(f"[EgoSMS] To {phone}: {r.text}")
