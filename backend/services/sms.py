import httpx

from ..config import EGOSMS_PASSWORD, EGOSMS_SENDER, EGOSMS_USERNAME, ENVIRONMENT

async def send_sms(phone: str, message: str) -> bool:
    """Send SMS via EgoSMS Uganda. Falls back to console log if unconfigured
    (dev/local), so the OTP flow works with zero external setup."""
    if not EGOSMS_USERNAME or not EGOSMS_PASSWORD:
        if ENVIRONMENT != "development":
            print("[SMS] Provider credentials are not configured; refusing to fake delivery")
            return False
        print(f"[SMS MOCK] To {phone}: {message}")
        return True

    number = phone.replace("+", "").replace(" ", "")
    if number.startswith("0"):
        number = "256" + number[1:]

    try:
        async with httpx.AsyncClient() as client:
            r = await client.get(
            "https://comms.egosms.co/api/v1/plain/",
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
        return "OK" in r.text.upper()
    except httpx.HTTPError as e:
        print(f"[EgoSMS] Connection error sending to {phone}: {e}")
        return False
