import asyncio

import httpx


def respond(request):
    page = request.url.params["page"]
    return httpx.Response(200, json={"title": "目录 " + page})


async def fetch(client, number):
    response = await client.get("/docs", params={"page": number})
    response.raise_for_status()
    return response.json()["title"]


async def main():
    transport = httpx.MockTransport(respond)
    async with httpx.AsyncClient(
        base_url="https://example.invalid",
        transport=transport,
    ) as client:
        titles = await asyncio.gather(fetch(client, 1), fetch(client, 2))
    print(titles)
    print(client.is_closed)


if __name__ == "__main__":
    asyncio.run(main())
