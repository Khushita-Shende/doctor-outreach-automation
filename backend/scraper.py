import asyncio
import pandas as pd
from playwright.async_api import async_playwright
from playwright_stealth import Stealth
import os
import re
import sys
from datetime import datetime
import database

# Fix console encoding errors on Windows
sys.stdout.reconfigure(encoding='utf-8')

def normalize_phone(raw_phone: str) -> str:
    """Strip all non-digits and normalize to 12-digit Indian format."""
    phone = re.sub(r'\D', '', str(raw_phone))
    if len(phone) == 10: return "91" + phone
    if len(phone) == 11 and phone.startswith("0"): return "91" + phone[1:]
    if len(phone) == 12 and phone.startswith("91"): return phone
    return phone

def build_search_queries(category: str, city: str):
    cat_lower = category.lower()
    city_name = city.strip() if city else "Nagpur"
    
    if "doctor" in cat_lower or "clinic" in cat_lower:
        return [
            f"Doctors in {city_name}",
            f"Dentists in {city_name}",
            f"Dermatologists in {city_name}",
            f"Pediatricians in {city_name}",
            f"Orthopedics in {city_name}",
            f"Gynecologists in {city_name}",
            f"Clinics in {city_name}"
        ]
    elif "cafe" in cat_lower or "coffee" in cat_lower or "bakery" in cat_lower:
        return [
            f"Cafes in {city_name}",
            f"Coffee Shops in {city_name}",
            f"Bakeries in {city_name}",
            f"Tea Cafes in {city_name}"
        ]
    elif "restaurant" in cat_lower or "food" in cat_lower or "hotel" in cat_lower:
        return [
            f"Restaurants in {city_name}",
            f"Dining Restaurants in {city_name}",
            f"Bistros in {city_name}",
            f"Family Restaurants in {city_name}"
        ]
    elif "shop" in cat_lower or "store" in cat_lower or "boutique" in cat_lower:
        return [
            f"Shops in {city_name}",
            f"Clothing Stores in {city_name}",
            f"Boutiques in {city_name}",
            f"Electronics Shops in {city_name}",
            f"Jewelry Shops in {city_name}"
        ]
    else:
        # Custom category
        return [
            f"{category} in {city_name}",
            f"Best {category} in {city_name}"
        ]

async def scrape_google_maps(category="Doctor", city="Nagpur", target_count=50):
    database.init_db()
    existing_leads = database.get_all_leads()
    existing_phones = set()
    existing_names = set()
    for l in existing_leads:
        p = normalize_phone(l['phone'])
        if p:
            existing_phones.add(p)
        existing_names.add(l['name'].strip().lower())

    search_queries = build_search_queries(category, city)
    print(f"\n[SCRAPER] Target Category: '{category}' | City: '{city}' | Target Count: {target_count}", flush=True)

    new_leads_added = 0
    seen_in_session = set()

    async with Stealth().use_async(async_playwright()) as p:
        browser = await p.chromium.launch(headless=False)
        context = await browser.new_context()
        page = await context.new_page()

        for search_query in search_queries:
            if new_leads_added >= target_count:
                break
                
            search_url = f"https://www.google.com/maps/search/{search_query.replace(' ', '+')}"
            print(f"\n--- Searching Google Maps: {search_query} ---", flush=True)
            try:
                await page.goto(search_url, timeout=60000)
            except Exception as e:
                print(f"Failed to load search page for {search_query}: {e}", flush=True)
                continue

            print("Waiting for results panel...", flush=True)
            try:
                await page.wait_for_selector('div[role="feed"]', timeout=25000)
            except Exception:
                try:
                    await page.wait_for_selector('div[role="article"]', timeout=15000)
                except:
                    print(f"No results container found for '{search_query}', skipping...", flush=True)
                    continue

            previous_item_count = 0
            stuck_scroll_count = 0

            print(f"Collecting items for '{search_query}'...", flush=True)
            while new_leads_added < target_count:
                items = await page.query_selector_all('div[role="article"]')
                current_item_count = len(items)

                if current_item_count == previous_item_count:
                    stuck_scroll_count += 1
                    if stuck_scroll_count >= 3:
                        print(f"[INFO] Reached end of results for '{search_query}'. Moving to next query.", flush=True)
                        break
                else:
                    stuck_scroll_count = 0
                    previous_item_count = current_item_count

                for item in items:
                    try:
                        title_el = await item.query_selector('div.fontHeadlineSmall')
                        if not title_el: continue
                        title = (await title_el.inner_text()).strip()

                        if title in seen_in_session: continue
                        seen_in_session.add(title)

                        if title.lower() in existing_names:
                            continue

                        await item.click()
                        await asyncio.sleep(2.5)

                        phone_loc = page.locator('button[data-tooltip="Copy phone number"]:visible')
                        raw_phone = (await phone_loc.first.inner_text()).strip() if await phone_loc.count() > 0 else "N/A"

                        website_loc = page.locator('a[data-tooltip="Open website"]:visible')
                        website = await website_loc.first.get_attribute("href") if await website_loc.count() > 0 else "N/A"

                        address_loc = page.locator('button[data-tooltip="Copy address"]:visible')
                        address = (await address_loc.first.inner_text()).strip() if await address_loc.count() > 0 else "N/A"

                        # Skip leads that ALREADY have a website or don't have a phone number
                        if website != "N/A":
                            continue
                            
                        if raw_phone == "N/A" or raw_phone == "":
                            continue
                            
                        norm_phone = normalize_phone(raw_phone)
                        if norm_phone in existing_phones or len(norm_phone) < 10:
                            continue

                        # Add lead to database
                        today_str = datetime.now().strftime("%Y-%m-%d")
                        
                        # Infer broad category label
                        assigned_cat = category.capitalize()
                        if category.lower() in ["doctor", "doctors"]: assigned_cat = "Doctor"
                        elif category.lower() in ["cafe", "cafes"]: assigned_cat = "Cafe"
                        elif category.lower() in ["restaurant", "restaurants"]: assigned_cat = "Restaurant"
                        elif category.lower() in ["shop", "shops"]: assigned_cat = "Shop"

                        lead_id = database.add_lead(
                            name=title,
                            category=assigned_cat,
                            city=city,
                            phone=raw_phone,
                            website=website,
                            address=address,
                            date_scraped=today_str
                        )

                        if lead_id:
                            existing_phones.add(norm_phone)
                            existing_names.add(title.lower())
                            new_leads_added += 1
                            print(f"[NEW LEAD #{new_leads_added}] {title} | {assigned_cat} | {raw_phone}", flush=True)

                        if new_leads_added >= target_count:
                            break

                    except Exception as e:
                        continue

                if new_leads_added >= target_count:
                    break

                feed = await page.query_selector('div[role="feed"]')
                if feed:
                    await feed.evaluate("node => node.scrollTop += 1200")
                    await asyncio.sleep(2.5)
                else:
                    break

        await browser.close()

    print(f"\n[COMPLETE] Scraped and added {new_leads_added} new leads for category '{category}'.", flush=True)

if __name__ == "__main__":
    category_arg = sys.argv[1] if len(sys.argv) > 1 else "Doctor"
    city_arg = sys.argv[2] if len(sys.argv) > 2 else "Nagpur"
    count_arg = int(sys.argv[3]) if len(sys.argv) > 3 else 30
    
    asyncio.run(scrape_google_maps(category=category_arg, city=city_arg, target_count=count_arg))
