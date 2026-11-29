import asyncio
import base64

import httpx

import config


class AIDisabled(Exception):
    pass


def enabled() -> bool:
    return bool(config.OPENAI_API_KEY)


async def generate_logo(prompt: str) -> bytes:
    if not enabled():
        raise AIDisabled
    full = (
        f"Professional minimalist vector-style logo: {prompt}. "
        "Flat design, clean shapes, centered, plain white background, no mockup, no extra text."
    )
    last_exc: Exception | None = None
    async with httpx.AsyncClient(timeout=httpx.Timeout(120.0, connect=10.0)) as client:
        for attempt in range(2):  # vaqtincha xatoda bir marta qayta urinadi
            try:
                r = await client.post(
                    "https://api.openai.com/v1/images/generations",
                    headers={"Authorization": f"Bearer {config.OPENAI_API_KEY}"},
                    json={"model": config.OPENAI_IMAGE_MODEL, "prompt": full, "size": "1024x1024", "n": 1},
                )
                if r.status_code >= 500 or r.status_code == 429:
                    raise httpx.HTTPStatusError("retryable", request=r.request, response=r)
                r.raise_for_status()
                item = r.json()["data"][0]
                if item.get("b64_json"):
                    return base64.b64decode(item["b64_json"])
                img = await client.get(item["url"])
                img.raise_for_status()
                return img.content
            except (httpx.TransportError, httpx.HTTPStatusError) as e:
                last_exc = e
                if isinstance(e, httpx.HTTPStatusError) and e.response.status_code not in (429, 500, 502, 503, 504):
                    raise
                await asyncio.sleep(2)
    raise last_exc or RuntimeError("AI xatosi")
