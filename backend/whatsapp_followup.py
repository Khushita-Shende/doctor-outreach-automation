import asyncio
import time
import pandas as pd
from playwright.async_api import async_playwright
import os
import random
from datetime import datetime, date
import re
import sys
import database

# Windows terminal encoding fix
sys.stdout.reconfigure(encoding='utf-8')

SESSION_DIR = "whatsapp_session"
DAILY_LIMIT = 20
DELAY_MIN = 40  # Anti-ban delay: randomized 40-90s
DELAY_MAX = 90

def parse_date(date_str):
    if not date_str or str(date_str).strip() == 'N/A' or pd.isna(date_str):
        return None
    try:
        cleaned_date = str(date_str).split(' ')[0].strip()
        return datetime.strptime(cleaned_date, "%Y-%m-%d").date()
    except Exception:
        return None

def calculate_days_elapsed(date_str, today):
    d = parse_date(date_str)
    if not d:
        return -1
    return (today - d).days

def format_greeting_and_niche(raw_name: str, category: str) -> tuple:
    """Recognizes solo practices vs team businesses for follow-ups."""
    name = str(raw_name).strip()
    name_clean = re.split(r'\s+[|\-–—]\s+', name)[0].strip()
    cat_lower = str(category).lower()
    name_lower = name.lower()
    
    # Doctor Solo Practice
    dr_match = re.search(r'(?i)\bdr\.?\s+([A-Za-z]+(?:\s+[A-Za-z]+){0,2})', name_clean)
    if dr_match:
        return dr_match.group(1).title(), "doctor", f"Dr. {dr_match.group(1).title()}"
    elif name_lower.startswith('dr.') or name_lower.startswith('dr '):
        clean = re.sub(r'(?i)^dr\.?\s+', '', name_clean).title()
        return clean, "doctor", f"Dr. {clean}"
    
    # Salon Solo Practice
    if any(w in name_lower for w in ['salon', 'spa', 'beauty', 'parlour', 'hair', 'nails']):
        clean_salon = re.sub(r'(?i)\s+(pvt|ltd|branch|studio|salon|spa)\b.*$', '', name_clean).strip().title()
        return clean_salon, "salon", clean_salon
    
    # Cafe Team
    if any(w in name_lower for w in ['cafe', 'coffee', 'bakery', 'bake', 'tea', 'espresso']):
        clean_cafe = re.sub(r'(?i)\s+(pvt|ltd|branch|cafe|bakery)\b.*$', '', name_clean).strip().title()
        return clean_cafe, "cafe", f"{clean_cafe} team"
        
    # Restaurant Team
    if any(w in name_lower for w in ['restaurant', 'dining', 'bistro', 'food', 'biryani', 'kitchen', 'pizzeria', 'dhabha']):
        clean_rest = re.sub(r'(?i)\s+(pvt|ltd|branch|restaurant|bistro)\b.*$', '', name_clean).strip().title()
        return clean_rest, "restaurant", f"{clean_rest} team"
        
    # Clothing / Boutique Shop Team
    if any(w in name_lower for w in ['boutique', 'fashion', 'clothing', 'apparel', 'wear', 'textile', 'saree', 'shop', 'store']):
        clean_shop = re.sub(r'(?i)\s+(pvt|ltd|branch|store|shop|boutique)\b.*$', '', name_clean).strip().title()
        return clean_shop, "shop", f"{clean_shop} team"
        
    # General Business Fallback
    clean_biz = re.sub(r'(?i)\s+(pvt|ltd|clinic|hospital|centre|center|branch|store|shop)\b.*$', '', name_clean).strip().title()
    if len(clean_biz) > 25: clean_biz = clean_biz[:25].strip()
    return clean_biz, "general", f"{clean_biz} team"

def get_followup_message(name, category, city, stage):
    biz_name, niche, greeting = format_greeting_and_niche(name, category)
    
    if niche == "doctor":
        if stage == 1:
            return f"Hi {greeting}, following up — the website preview for {biz_name} is ready whenever you want to see it. Just 2 mins to check."
        elif stage == 2:
            return f"Hi {greeting}, quick one — patients are still landing on competitor clinic sites over {biz_name}. Preview's still open if you want it."
        elif stage == 3:
            return f"Hi {greeting}, last check-in — happy to send the {biz_name} site preview if useful, no pressure either way."

    elif niche == "cafe":
        if stage == 1:
            return f"Hi {greeting}, circling back — the digital menu preview for {biz_name} is ready. Takes 2 mins to look."
        elif stage == 2:
            return f"Hi {greeting}, weekend crowd's still checking menus online first — preview for {biz_name} is still up if you'd like to see it."
        elif stage == 3:
            return f"Hi {greeting}, last nudge — menu preview for {biz_name} is ready whenever, no rush."

    elif niche == "restaurant":
        if stage == 1:
            return f"Hi {greeting}, following up on the website + menu preview for {biz_name} — ready whenever you want a look."
        elif stage == 2:
            return f"Hi {greeting}, group bookings are still going to sites with online menus. Preview for {biz_name} is here if useful."
        elif stage == 3:
            return f"Hi {greeting}, closing the loop — preview for {biz_name} is ready if you'd like it, otherwise no worries."

    elif niche == "shop":
        if stage == 1:
            return f"Hi {greeting}, following up on the catalog site preview for {biz_name} — ready to view anytime."
        elif stage == 2:
            return f"Hi {greeting}, shoppers are still browsing catalogs online before visiting — preview for {biz_name} is still open."
        elif stage == 3:
            return f"Hi {greeting}, last one from me — preview for {biz_name} is ready if it's useful."

    elif niche == "salon":
        if stage == 1:
            return f"Hi {greeting}, following up — the site preview for {biz_name} is ready whenever you want to check it out."
        elif stage == 2:
            return f"Hi {greeting}, clients are still picking salons with pricing/photos online — preview for {biz_name} is still available."
        elif stage == 3:
            return f"Hi {greeting}, last nudge — happy to send it over for {biz_name} if useful, otherwise no worries."

    else:
        if stage == 1:
            return f"Hi {greeting}, following up on the website preview for {biz_name} — ready to check out anytime."
        elif stage == 2:
            return f"Hi {greeting}, customers are still looking up business sites online — preview for {biz_name} is still open."
        elif stage == 3:
            return f"Hi {greeting}, last nudge — happy to send the preview for {biz_name} over if useful, otherwise no worries."
            
    return ""

async def wait_for_msgbox(page, timeout=25):
    selectors = [
        'div[aria-placeholder="Type a message"]',
        'div[contenteditable="true"][data-tab="10"]',
        'div[contenteditable="true"][data-tab="6"]',
        'footer div[contenteditable="true"]',
        'div[data-testid="conversation-compose-box-input"]',
    ]
    start = time.time()
    while time.time() - start < timeout:
        for sel in selectors:
            try:
                el = await page.query_selector(sel)
                if el:
                    return el, False
            except:
                pass
        if await is_invalid_number(page):
            return None, True
        await asyncio.sleep(0.8)
    return None, False

async def is_invalid_number(page):
    try:
        body_text = await page.inner_text("body")
        for phrase in ["isn't on whatsapp", "is not on whatsapp", "invalid phone number", "phone number shared via url is invalid", "number isn't on"]:
            if phrase in body_text.lower():
                return True
    except:
        pass
    return False

async def dismiss_popup(page):
    try:
        ok_selectors = [
            'div[role="button"]:has-text("OK")',
            'button:has-text("OK")',
            'div:has-text("OK")',
        ]
        for sel in ok_selectors:
            try:
                el = page.locator(sel).first
                if await el.is_visible():
                    await el.click()
                    print("  Dismissed popup via click.", flush=True)
                    await asyncio.sleep(1)
                    return True
            except:
                pass
        await page.keyboard.press("Enter")
        print("  Dismissed popup via Enter key.", flush=True)
        await asyncio.sleep(1)
        return True
    except Exception as e:
        print(f"  Error dismissing popup: {e}", flush=True)
    return False

async def send_followups():
    database.init_db()
    leads = database.get_all_leads(status="Sent")
    today = date.today()
    
    eligible_followups = []
    
    for lead in leads:
        stage = lead.get('followup_stage', 0)
        sent_date_str = lead.get('sent_date', 'N/A')
        f1_date_str = lead.get('followup_1_date', 'N/A')
        f2_date_str = lead.get('followup_2_date', 'N/A')
        
        if stage == 0:
            days = calculate_days_elapsed(sent_date_str, today)
            if days >= 3:
                eligible_followups.append((lead, 1))
        elif stage == 1:
            days = calculate_days_elapsed(f1_date_str, today)
            if days >= 4:
                eligible_followups.append((lead, 2))
        elif stage == 2:
            days = calculate_days_elapsed(f2_date_str, today)
            if days >= 3:
                eligible_followups.append((lead, 3))

    if not eligible_followups:
        print("No follow-ups due today.", flush=True)
        return

    print(f"Found {len(eligible_followups)} pending follow-ups due today.", flush=True)

    async with async_playwright() as p:
        user_data_dir = os.path.join(os.getcwd(), SESSION_DIR)
        context = await p.chromium.launch_persistent_context(
            user_data_dir,
            headless=False,
            args=["--start-maximized"]
        )
        
        page = context.pages[0] if context.pages else await context.new_page()
        await page.goto("https://web.whatsapp.com", wait_until="domcontentloaded", timeout=60000)
        
        print("Checking WhatsApp login status...", flush=True)
        logged_in = False
        for attempt in range(24):
            chat_list = await page.query_selector('div[aria-label="Chat list"], div[data-testid="chat-list"]')
            if chat_list:
                print("WhatsApp is CONNECTED. Starting follow-ups...", flush=True)
                logged_in = True
                break
            
            qr_code = await page.query_selector('canvas[aria-label*="QR"], div[data-testid="qrcode"]')
            if qr_code:
                print(f"QR CODE DETECTED — Please scan with your phone! ({attempt+1}/24)", flush=True)
            else:
                print(f"Loading... ({attempt+1}/24)", flush=True)
            
            await asyncio.sleep(5)
        
        if not logged_in:
            print("ERROR: WhatsApp is NOT logged in. Please use 'Link WhatsApp' on dashboard first.", flush=True)
            await context.close()
            return
        
        sent_count = 0
        today_str = today.strftime("%Y-%m-%d")
        
        for lead, due_stage in eligible_followups:
            if sent_count >= DAILY_LIMIT:
                print(f"Goal Reached: Successfully sent {DAILY_LIMIT} follow-ups today!", flush=True)
                break

            lead_id = lead['id']
            raw_name = lead['name']
            category = lead['category']
            city = lead['city']
            raw_phone = str(lead['phone'])
            phone = re.sub(r'\D', '', raw_phone)
            
            if len(phone) == 10: phone = "91" + phone
            elif len(phone) == 11 and phone.startswith("0"): phone = "91" + phone[1:]
            elif len(phone) == 12 and phone.startswith("91"): pass
            else:
                continue

            print(f"[{sent_count+1}/{DAILY_LIMIT}] Sending Follow-up Stage {due_stage} to {raw_name} ({category})...", flush=True)
            message = get_followup_message(raw_name, category, city, due_stage)

            try:
                try:
                    await page.goto(
                        f"https://web.whatsapp.com/send?phone={phone}&text=",
                        wait_until="domcontentloaded",
                        timeout=30000
                    )
                except Exception:
                    pass
                
                await asyncio.sleep(2)

                if await is_invalid_number(page):
                    print(f"  SKIP: Not on WhatsApp.", flush=True)
                    await dismiss_popup(page)
                    database.update_lead_status(lead_id, "Not on WhatsApp")
                    continue

                msg_box, is_invalid = await wait_for_msgbox(page, timeout=20)

                if is_invalid:
                    print(f"  SKIP: Not on WhatsApp.", flush=True)
                    await dismiss_popup(page)
                    database.update_lead_status(lead_id, "Not on WhatsApp")
                    continue
                
                if not msg_box:
                    print(f"  TIMEOUT: {raw_name} — Chat did not load in 20s, skipping.", flush=True)
                    continue
                
                await msg_box.click()
                await asyncio.sleep(0.5)
                await page.keyboard.press("Control+A")
                await page.keyboard.press("Backspace")
                await msg_box.fill(message)
                await asyncio.sleep(1)
                await page.keyboard.press("Enter")
                await asyncio.sleep(3)

                database.update_followup(lead_id, due_stage, today_str)
                sent_count += 1
                print(f"SUCCESS: Follow-up Stage {due_stage} delivered to {raw_name} ({sent_count}/{DAILY_LIMIT})", flush=True)

                if sent_count < DAILY_LIMIT:
                    wait_time = random.randint(DELAY_MIN, DELAY_MAX)
                    print(f"Waiting {wait_time}s (randomized anti-ban delay) for next contact...", flush=True)
                    await asyncio.sleep(wait_time)

            except Exception as e:
                print(f"Retrying next lead due to error: {e}", flush=True)
                continue

        await context.close()
        print(f"\nBATCH FINISHED. Total successful follow-ups sent: {sent_count}", flush=True)

if __name__ == "__main__":
    asyncio.run(send_followups())
