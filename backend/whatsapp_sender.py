import asyncio
import time
import pandas as pd
from playwright.async_api import async_playwright
import os
import random
from datetime import datetime
import re
import sys
import database

# Windows terminal encoding fix
sys.stdout.reconfigure(encoding='utf-8')

SESSION_DIR = "whatsapp_session"
DAILY_LIMIT = 15  # Anti-ban safety: Cap single batch to 15 messages max
DELAY_MIN = 40     # Anti-ban safety: 40-90s randomized inter-message delay
DELAY_MAX = 90

def format_greeting_and_niche(raw_name: str, category: str) -> tuple:
    """Recognize solo practice vs team business."""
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

def get_message_template(name, category, city, template_index):
    city_name = city if city and city != 'N/A' else 'your city'
    biz_name, niche, greeting = format_greeting_and_niche(name, category)
    
    # 3 PHRASING VARIANTS PER NICHE (ROTATES CONTINUOUSLY FOR A/B LOGGING & PATTERN MASKING)
    if niche == "doctor":
        templates = [
            f"Hi {greeting}, saw {biz_name} in {city_name} has no website linked on Google Maps.\n\nPatients today check timings & fees online first — no site means they're booking with clinics that have one.\n\nI've mocked up a quick site preview for {biz_name}. Want me to send it?",
            f"Hi {greeting}, noticed your clinic listing in {city_name} has no website linked.\n\nMost patients check doctor timings & consultation info on mobile before visiting — right now competitor clinics are capturing those bookings.\n\nI built a quick site preview for {biz_name}. Want to check it out?",
            f"Hi {greeting}, saw {biz_name} on Google Maps in {city_name} doesn't have an active website.\n\nPatients search online first before calling — having a clean clinic page gives you a big advantage.\n\nCreated a quick website mockup for {biz_name}. Send it over?"
        ]
    elif niche == "cafe":
        templates = [
            f"Hi {greeting}, noticed no digital menu or website on your Maps listing in {city_name}.\n\nWeekend crowd checks menu + photos online before showing up — you're losing that walk-in traffic to cafes that have one.\n\nBuilt a sample digital menu for {biz_name}. Send it over?",
            f"Hi {greeting}, saw {biz_name} on Google Maps in {city_name} doesn't have a digital menu linked.\n\nFood lovers look up menus on their phones before stepping out — having a digital menu page brings more weekend walk-ins.\n\nMade a quick sample menu for {biz_name}. Want to take a look?",
            f"Hi {greeting}, noticed your Maps profile for {biz_name} in {city_name} has no website or menu.\n\nCustomers search online menus before visiting — right now nearby cafes are getting that traffic.\n\nPut together a sample digital menu for {biz_name}. Want me to send it?"
        ]
    elif niche == "restaurant":
        templates = [
            f"Hi {greeting}, your Maps listing in {city_name} has no menu or booking link.\n\nFamilies & groups search menus + reservations online before planning dinners — right now that's going to competitors.\n\nMade a quick website + menu concept for {biz_name}. Want a look?",
            f"Hi {greeting}, noticed {biz_name} in {city_name} has no website or digital menu on Google Maps.\n\nGroup party & dinner bookings happen after people check online menus first.\n\nBuilt a quick website + menu layout for {biz_name}. Send it over?",
            f"Hi {greeting}, saw your Maps profile for {biz_name} in {city_name} is missing a website link.\n\nDiners look up reservation info and food photos online before heading out.\n\nCreated a quick sample site for {biz_name}. Want to see it?"
        ]
    elif niche == "shop":
        templates = [
            f"Hi {greeting}, noticed no website linked on your Maps profile in {city_name}.\n\nShoppers browse catalogs on mobile before visiting — without one, you're invisible to that pre-visit search.\n\nPut together a sample catalog site for {biz_name}. Send it over?",
            f"Hi {greeting}, saw {biz_name} in {city_name} has no catalog website listed on Google Maps.\n\nCustomers check new arrivals and products on their phone before visiting the shop.\n\nBuilt a mobile catalog preview for {biz_name}. Want a look?",
            f"Hi {greeting}, noticed your Maps listing in {city_name} has no website for {biz_name}.\n\nRetail shoppers search online collections first before shopping in person.\n\nMade a sample catalog site for {biz_name}. Want me to send it?"
        ]
    elif niche == "salon":
        templates = [
            f"Hi {greeting}, saw no website on your Maps listing in {city_name}.\n\nClients check services, pricing & photos online before booking — no site means they're picking a salon that has one.\n\nMade a quick site preview for {biz_name}. Want to see it?",
            f"Hi {greeting}, noticed {biz_name} in {city_name} has no website linked on Google Maps.\n\nClients search pricing & appointment info on mobile before booking their service.\n\nBuilt a quick service & price list site preview for {biz_name}. Send it over?",
            f"Hi {greeting}, saw your Maps profile in {city_name} for {biz_name} has no site listed.\n\nPeople look up salon photos & service lists online first before calling.\n\nPut together a quick site preview for {biz_name}. Want a look?"
        ]
    else:
        templates = [
            f"Hi {greeting}, saw no website linked on your Maps profile in {city_name}.\n\nCustomers search online first before choosing a business — no site means they're picking competitors who have one.\n\nMade a quick site preview for {biz_name}. Want to see it?",
            f"Hi {greeting}, noticed {biz_name} in {city_name} has no website listed on Google Maps.\n\nPeople look up business info and services on mobile before visiting or calling.\n\nBuilt a quick sample website preview for {biz_name}. Send it over?"
        ]
    
    variant_num = (template_index % len(templates)) + 1
    return templates[variant_num - 1], f"Variant {variant_num}"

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
                    print("  Dismissed invalid number popup.", flush=True)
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

async def send_whatsapp_messages(category_filter="All", limit=15):
    database.init_db()
    leads = database.get_all_leads(category=category_filter, status="Pending")
    
    if not leads:
        print(f"No pending leads found for category '{category_filter}'. All done!", flush=True)
        return

    # Cap single batch to 15 messages max for anti-ban pattern breaking
    batch_limit = min(limit, 15)
    print(f"Found {len(leads)} pending leads for category '{category_filter}'. Starting safe batch of up to {batch_limit} messages...", flush=True)

    async with async_playwright() as p:
        user_data_dir = os.path.join(os.getcwd(), SESSION_DIR)
        context = await p.chromium.launch_persistent_context(
            user_data_dir,
            headless=False,
            args=["--start-maximized", "--no-sandbox"]
        )

        page = context.pages[0] if context.pages else await context.new_page()

        print("Opening WhatsApp Web...", flush=True)
        try:
            await page.goto("https://web.whatsapp.com", wait_until="domcontentloaded", timeout=60000)
        except Exception as e:
            print(f"ERROR loading WhatsApp: {e}", flush=True)
            await context.close()
            sys.exit(1)

        print("Waiting for WhatsApp connection...", flush=True)
        logged_in = False
        for attempt in range(24):
            try:
                chat_list = await page.query_selector('div[aria-label="Chat list"], div[data-testid="chat-list"]')
                if chat_list:
                    print("WhatsApp CONNECTED! Starting outreach...", flush=True)
                    logged_in = True
                    break
                qr = await page.query_selector('canvas[aria-label*="QR"], div[data-testid="qrcode"]')
                if qr:
                    print(f"QR CODE shown — Please scan with your phone! ({attempt+1}/24)", flush=True)
                else:
                    print(f"Loading... ({attempt+1}/24)", flush=True)
            except:
                print(f"Loading... ({attempt+1}/24)", flush=True)
            await asyncio.sleep(5)

        if not logged_in:
            print("ERROR: WhatsApp NOT logged in. Please use 'Link WhatsApp' on dashboard first.", flush=True)
            await context.close()
            sys.exit(1)

        sent_count = 0
        today_str = datetime.now().strftime("%Y-%m-%d")

        for lead in leads:
            if sent_count >= batch_limit:
                print(f"SAFE BATCH CAP REACHED: Sent {batch_limit} messages in this batch. Forcing cooldown.", flush=True)
                break

            lead_id = lead['id']
            raw_name = lead['name']
            category = lead['category']
            city = lead['city']
            raw_phone = str(lead['phone'])
            phone = re.sub(r'\D', '', raw_phone)

            # Check permanent exclusion guard
            if database.is_permanently_excluded(phone):
                print(f"SKIP: {raw_name} ({phone}) — Hard-blocked / Opted Out.", flush=True)
                continue

            if len(phone) == 10: phone = "91" + phone
            elif len(phone) == 11 and phone.startswith("0"): phone = "91" + phone[1:]
            elif len(phone) == 12 and phone.startswith("91"): pass
            else:
                print(f"SKIP: {raw_name} — invalid phone format: {raw_phone}", flush=True)
                database.update_lead_status(lead_id, "Invalid Phone")
                continue

            message, variant_label = get_message_template(raw_name, category, city, sent_count)
            print(f"[{sent_count+1}/{batch_limit}] → {raw_name} ({category} | {phone}) | Using {variant_label}", flush=True)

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
                    if await is_invalid_number(page):
                        print(f"  SKIP: Not on WhatsApp.", flush=True)
                        await dismiss_popup(page)
                        database.update_lead_status(lead_id, "Not on WhatsApp")
                    else:
                        print(f"  TIMEOUT: Message box not found after 20s. Skipping {raw_name}.", flush=True)
                    continue

                await msg_box.click()
                await asyncio.sleep(0.5)
                await page.keyboard.press("Control+A")
                await page.keyboard.press("Backspace")
                await msg_box.fill(message)
                await asyncio.sleep(1)
                await page.keyboard.press("Enter")
                await asyncio.sleep(3)

                # Log template variant sent for future A/B testing analytics
                database.update_lead_status(lead_id, "Yes", today_str, variant_label)
                sent_count += 1
                print(f"  SUCCESS! Delivered message ({variant_label}) to {raw_name} ({sent_count}/{batch_limit})", flush=True)

                if sent_count < batch_limit:
                    wait_time = random.randint(DELAY_MIN, DELAY_MAX)
                    print(f"  Waiting {wait_time}s (randomized anti-ban delay) before next contact...", flush=True)
                    await asyncio.sleep(wait_time)

            except Exception as e:
                print(f"  ERROR on {raw_name}: {e}", flush=True)
                continue

        await context.close()
        print(f"\nSAFE BATCH DONE. Sent {sent_count}/{batch_limit} messages in this run.", flush=True)

if __name__ == "__main__":
    category_arg = sys.argv[1] if len(sys.argv) > 1 else "All"
    limit_arg = int(sys.argv[2]) if len(sys.argv) > 2 else 15
    asyncio.run(send_whatsapp_messages(category_filter=category_arg, limit=limit_arg))
