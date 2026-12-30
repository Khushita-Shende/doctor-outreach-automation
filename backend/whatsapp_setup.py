import asyncio
from playwright.async_api import async_playwright
import os

async def setup_whatsapp():
    async with async_playwright() as p:
        # Create a directory for the session data if it doesn't exist
        user_data_dir = os.path.join(os.getcwd(), "whatsapp_session")
        if not os.path.exists(user_data_dir):
            os.makedirs(user_data_dir)

        print(f"Opening WhatsApp Web in a persistent session...")
        print(f"Session data will be saved in: {user_data_dir}")
        
        # Launch browser with persistent context
        context = await p.chromium.launch_persistent_context(
            user_data_dir,
            headless=False,
            args=["--start-maximized"]
        )
        
        page = context.pages[0] if context.pages else await context.new_page()
        await page.goto("https://web.whatsapp.com")
        
        print("\n" + "="*50)
        print("ACTION REQUIRED: PLEASE SCAN THE QR CODE ON THE BROWSER WINDOW.")
        print("I will wait until you are logged in (or you can close the window when done).")
        print("="*50 + "\n")

        # Wait for the search box or chat list to appear (signaling login)
        try:
            await page.wait_for_selector('div[contenteditable="true"]', timeout=300000) # 5 minutes
            print("Login successful! Session saved.")
        except Exception:
            print("Login timed out or window closed.")

        await context.close()

if __name__ == "__main__":
    asyncio.run(setup_whatsapp())
