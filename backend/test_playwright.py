import asyncio
from playwright.async_api import async_playwright
import sys

async def test():
    print("Starting test...", flush=True)
    async with async_playwright() as p:
        print("Launching browser...", flush=True)
        browser = await p.chromium.launch(headless=True)
        print("Browser launched. Opening page...", flush=True)
        page = await browser.new_page()
        print("Page opened. Navigating to google...", flush=True)
        await page.goto("https://www.google.com")
        print(f"Title: {await page.title()}", flush=True)
        await browser.close()
    print("Test finished.", flush=True)

if __name__ == "__main__":
    asyncio.run(test())
