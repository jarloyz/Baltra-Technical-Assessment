import httpx
import asyncio
import logging
import json
from .config import settings

async def send_text(to_e164: str, body: str) -> tuple[bool, str | None, str | None]:
    """
    Sends a WhatsApp text message. Returns (ok, wa_message_id, error).
    Includes simple retries (e.g., 3 attempts with backoff) and captures rate limits (HTTP 429) with delayed retry.
    """
    url = f"{settings.WHATSAPP_CLOUD_API_URL}/{settings.WHATSAPP_PHONE_NUMBER_ID}/messages"
    headers = {
        "Authorization": f"Bearer {settings.WHATSAPP_ACCESS_TOKEN}",
        "Content-Type": "application/json"
    }
    use_template = (settings.WHATSAPP_DEFAULT_TYPE.lower() == "template")
    if use_template:
        payload = {
            "messaging_product": "whatsapp",
            # Some examples omit '+', we strip it to be permissive
            "to": to_e164.lstrip("+"),
            "type": "template",
            "template": {
                "name": settings.WHATSAPP_TEMPLATE_NAME or "hello_world",
                "language": {"code": settings.WHATSAPP_TEMPLATE_LANGUAGE or "en_US"},
            },
        }
    else:
        payload = {
            "messaging_product": "whatsapp",
            # Normalize: send digits only (no '+') for consistency with template flow
            "to": to_e164.lstrip("+"),
            "type": "text",
            "text": {"preview_url": False, "body": body},
        }

    max_retries = 3
    base_delay = 1  # seconds

    for attempt in range(max_retries):
        try:
            async with httpx.AsyncClient() as client:
                # Log a cURL-style preview of the outgoing request (token redacted)
                payload_json = json.dumps(payload, separators=(",", ":"))
                curl_preview = (
                    f"curl -sS -X POST \"{url}\" "
                    f"-H \"Authorization: Bearer <TOKEN>\" "
                    f"-H \"Content-Type: application/json\" "
                    f"-d '{payload_json}'"
                )
                logging.info("WhatsApp cURL preview | %s", curl_preview)
                response = await client.post(url, headers=headers, json=payload)
                response.raise_for_status()
                response_data = response.json()
                wa_message_id = response_data.get("messages", [{}])[0].get("id")
                logging.info(
                    "WhatsApp send OK | to=%s attempt=%d status=%d wa_message_id=%s",
                    to_e164,
                    attempt + 1,
                    response.status_code,
                    wa_message_id,
                )
                # Log full API response body for troubleshooting
                try:
                    from json import dumps as _jdumps
                    logging.info("WhatsApp response body | %s", _jdumps(response_data, separators=(",", ":")))
                except Exception:
                    logging.info("WhatsApp raw response text | %s", response.text[:1000])
                return True, wa_message_id, None
        except httpx.HTTPStatusError as e:
            error_message = f"HTTP Error: {e.response.status_code} - {e.response.text}"
            if e.response.status_code in (401, 403):
                logging.error(
                    "WhatsApp send AUTH error | to=%s attempt=%d status=%d hint=token expired/invalid details=%s",
                    to_e164,
                    attempt + 1,
                    e.response.status_code,
                    e.response.text[:500],
                )
            else:
                logging.warning(
                    "WhatsApp send HTTP error | to=%s attempt=%d status=%d details=%s",
                    to_e164,
                    attempt + 1,
                    e.response.status_code,
                    e.response.text[:500],
                )

            if e.response.status_code == 429:  # Rate limit
                retry_after = int(e.response.headers.get("Retry-After", base_delay * (2 ** attempt)))
                logging.warning("WhatsApp 429 rate limited | to=%s retry_after=%s", to_e164, retry_after)
                await asyncio.sleep(retry_after)
            elif 400 <= e.response.status_code < 500: # Client error, no retry
                return False, None, error_message
            else: # Server error or other, retry
                await asyncio.sleep(base_delay * (2 ** attempt))
        except httpx.RequestError as e:
            error_message = f"Request Error: {e}"
            logging.warning(
                "WhatsApp network error | to=%s attempt=%d error=%s",
                to_e164,
                attempt + 1,
                str(e),
            )
            await asyncio.sleep(base_delay * (2 ** attempt))

    logging.error(
        "WhatsApp send FAILED after retries | to=%s attempts=%d",
        to_e164,
        max_retries,
    )
    return False, None, f"Failed to send message to {to_e164} after {max_retries} attempts."
