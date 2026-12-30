import sqlite3
import os
import pandas as pd
from datetime import datetime
import urllib.request
import json
from dotenv import load_dotenv

load_dotenv()

DB_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "leads.db")
EXCEL_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "leads", "doctors_nagpur.xlsx")

def get_connection():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn

def init_db():
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS leads (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        name TEXT NOT NULL,
        category TEXT DEFAULT 'Doctor',
        city TEXT DEFAULT 'Nagpur',
        phone TEXT NOT NULL UNIQUE,
        website TEXT DEFAULT 'N/A',
        address TEXT DEFAULT 'N/A',
        date_scraped TEXT,
        message_sent TEXT DEFAULT 'No',
        sent_date TEXT DEFAULT 'N/A',
        template_variant TEXT DEFAULT 'N/A',
        reply_status TEXT DEFAULT 'No Reply',
        reply_text TEXT DEFAULT 'N/A',
        followup_stage INTEGER DEFAULT 0,
        followup_1_date TEXT DEFAULT 'N/A',
        followup_2_date TEXT DEFAULT 'N/A',
        followup_3_date TEXT DEFAULT 'N/A'
    )
    """)
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS system_config (
        key TEXT PRIMARY KEY,
        value TEXT
    )
    """)
    conn.commit()

    # Migration for existing DB schema
    try:
        cursor.execute("ALTER TABLE leads ADD COLUMN template_variant TEXT DEFAULT 'N/A'")
    except Exception:
        pass
    try:
        cursor.execute("ALTER TABLE leads ADD COLUMN reply_status TEXT DEFAULT 'No Reply'")
    except Exception:
        pass
    try:
        cursor.execute("ALTER TABLE leads ADD COLUMN reply_text TEXT DEFAULT 'N/A'")
    except Exception:
        pass
        
    conn.commit()
    conn.close()
    
    # Auto-import existing excel if db is empty
    import_from_excel_if_needed()

def send_telegram_alert(name, phone, reply_text):
    """Send Telegram push notification for 🔥 Warm Leads."""
    bot_token = os.getenv("TELEGRAM_BOT_TOKEN", "").strip()
    chat_id = os.getenv("TELEGRAM_CHAT_ID", "").strip()
    
    if not bot_token or not chat_id:
        print("[TELEGRAM ALERT] Telegram Bot Token/Chat ID not configured in .env. Skipping push notification.", flush=True)
        return False
        
    try:
        url = f"https://api.telegram.org/bot{bot_token}/sendMessage"
        text_msg = f"🔥 WARM LEAD ALERT!\n\n🏢 Business: {name}\n📞 Phone: {phone}\n💬 Reply: '{reply_text}'"
        payload = json.dumps({"chat_id": chat_id, "text": text_msg}).encode('utf-8')
        req = urllib.request.Request(url, data=payload, headers={'Content-Type': 'application/json'})
        with urllib.request.urlopen(req) as resp:
            if resp.status == 200:
                print(f"[TELEGRAM ALERT] 🔥 Sent warm lead alert for {name} ({phone}) to Telegram!", flush=True)
                return True
    except Exception as e:
        print(f"[TELEGRAM ALERT] Error sending Telegram alert: {e}", flush=True)
    return False

def check_and_update_outreach_cooldown(cooldown_minutes=60):
    """Enforce timestamp-based database cooldown between outreach batches."""
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT value FROM system_config WHERE key = 'last_outreach_run'")
    row = cursor.fetchone()
    now = datetime.now()
    
    if row and row['value']:
        try:
            last_run = datetime.strptime(row['value'], "%Y-%m-%d %H:%M:%S")
            elapsed_mins = (now - last_run).total_seconds() / 60.0
            if elapsed_mins < cooldown_minutes:
                remaining = int(cooldown_minutes - elapsed_mins)
                conn.close()
                return False, f"Cooldown active! Please wait {remaining} more minutes before starting another outreach batch."
        except Exception:
            pass
            
    cursor.execute("INSERT OR REPLACE INTO system_config (key, value) VALUES ('last_outreach_run', ?)", (now.strftime("%Y-%m-%d %H:%M:%S"),))
    conn.commit()
    conn.close()
    return True, "Cooldown check passed."

def import_from_excel_if_needed():
    excel_abs = os.path.abspath(EXCEL_PATH)
    if not os.path.exists(excel_abs):
        return
    
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT COUNT(*) as cnt FROM leads")
    row = cursor.fetchone()
    count = row['cnt'] if row else 0
    
    if count == 0:
        print("[DB] Importing existing leads from Excel into SQLite database...", flush=True)
        try:
            df = pd.read_excel(excel_abs).fillna('N/A')
            inserted = 0
            for _, r in df.iterrows():
                name = str(r.get('Name', '')).strip()
                phone = str(r.get('Phone', '')).strip()
                if not name or not phone or phone == 'N/A':
                    continue
                website = str(r.get('Website', 'N/A'))
                address = str(r.get('Address', 'N/A'))
                date_scraped = str(r.get('Date', datetime.now().strftime("%Y-%m-%d")))
                message_sent = str(r.get('Message_Sent', 'No'))
                sent_date = str(r.get('Sent_Date', 'N/A'))
                
                cat = "Doctor"
                name_lower = name.lower()
                if any(w in name_lower for w in ['cafe', 'coffee', 'bakery', 'tea']):
                    cat = "Cafe"
                elif any(w in name_lower for w in ['restaurant', 'hotel', 'dining', 'bistro', 'food', 'biryani', 'kitchen']):
                    cat = "Restaurant"
                elif any(w in name_lower for w in ['shop', 'store', 'mart', 'supermarket', 'textile', 'jewellers']):
                    cat = "Shop"
                
                try:
                    cursor.execute("""
                    INSERT OR IGNORE INTO leads 
                    (name, category, city, phone, website, address, date_scraped, message_sent, sent_date, followup_stage, followup_1_date, followup_2_date, followup_3_date)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """, (
                        name, cat, 'Nagpur', phone, website, address, date_scraped,
                        message_sent, sent_date,
                        int(r.get('Followup_Stage', 0) if str(r.get('Followup_Stage', 0)).isdigit() else 0),
                        str(r.get('Followup_1_Date', 'N/A')),
                        str(r.get('Followup_2_Date', 'N/A')),
                        str(r.get('Followup_3_Date', 'N/A'))
                    ))
                    inserted += 1
                except Exception:
                    pass
            conn.commit()
            print(f"[DB] Imported {inserted} leads into SQLite database successfully.", flush=True)
        except Exception as e:
            print(f"[DB] Excel import failed: {e}", flush=True)
    conn.close()

def is_permanently_excluded(phone):
    """Check if phone number is hard-blocked / opted out or invalid."""
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("""
    SELECT message_sent, reply_status FROM leads WHERE phone = ?
    """, (phone,))
    row = cursor.fetchone()
    conn.close()
    if row:
        sent = str(row['message_sent'])
        reply = str(row['reply_status'])
        if sent in ['Opted Out', 'Invalid Phone', 'Not on WhatsApp'] or reply == 'Opted Out':
            return True
    return False

def sync_to_excel():
    """Sync all leads from SQLite back to Excel for compatibility and export."""
    try:
        conn = get_connection()
        df = pd.read_sql_query("SELECT name as Name, category as Category, city as City, phone as Phone, website as Website, address as Address, date_scraped as Date, message_sent as Message_Sent, sent_date as Sent_Date, template_variant as Template_Variant, reply_status as Reply_Status, reply_text as Reply_Text, followup_stage as Followup_Stage, followup_1_date as Followup_1_Date, followup_2_date as Followup_2_Date, followup_3_date as Followup_3_Date FROM leads ORDER BY id DESC", conn)
        conn.close()
        
        excel_abs = os.path.abspath(EXCEL_PATH)
        os.makedirs(os.path.dirname(excel_abs), exist_ok=True)
        df.to_excel(excel_abs, index=False)
        return True
    except Exception as e:
        print(f"[DB] Sync to Excel error: {e}", flush=True)
        return False

def add_lead(name, category, city, phone, website, address, date_scraped):
    if is_permanently_excluded(phone):
        print(f"[DB EXCLUSION GUARD] Skipping {phone} — lead is permanently opted out or invalid.", flush=True)
        return None

    conn = get_connection()
    cursor = conn.cursor()
    try:
        cursor.execute("""
        INSERT INTO leads (name, category, city, phone, website, address, date_scraped, message_sent, sent_date)
        VALUES (?, ?, ?, ?, ?, ?, ?, 'No', 'N/A')
        """, (name, category, city, phone, website, address, date_scraped))
        conn.commit()
        lead_id = cursor.lastrowid
        conn.close()
        sync_to_excel()
        return lead_id
    except sqlite3.IntegrityError:
        conn.close()
        return None

def get_all_leads(category="All", status="All", search=""):
    conn = get_connection()
    query = "SELECT * FROM leads WHERE 1=1"
    params = []
    
    if category and category != "All":
        query += " AND category = ?"
        params.append(category)
        
    if status and status != "All":
        if status == "Pending":
            query += " AND message_sent = 'No'"
        elif status == "Sent":
            query += " AND message_sent = 'Yes'"
        elif status == "Interested":
            query += " AND reply_status = 'Interested'"
        elif status == "Opted Out":
            query += " AND (message_sent = 'Opted Out' OR reply_status = 'Opted Out')"
        elif status == "Failed":
            query += " AND message_sent IN ('Invalid Phone', 'Not on WhatsApp')"
            
    if search and search.strip():
        query += " AND (name LIKE ? OR phone LIKE ? OR city LIKE ?)"
        term = f"%{search.strip()}%"
        params.extend([term, term, term])
        
    query += " ORDER BY id DESC"
    
    cursor = conn.cursor()
    cursor.execute(query, params)
    rows = cursor.fetchall()
    conn.close()
    return [dict(r) for r in rows]

def update_lead_status(lead_id, message_sent, sent_date="N/A", template_variant="N/A"):
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("""
    UPDATE leads SET message_sent = ?, sent_date = ?, template_variant = ? WHERE id = ?
    """, (message_sent, sent_date, template_variant, lead_id))
    conn.commit()
    conn.close()
    sync_to_excel()

def classify_and_handle_reply(phone, reply_text):
    """Corrected Priority Classifier: Opt-out checked FIRST, 'ok' removed from interest list."""
    text_lower = reply_text.lower().strip()
    
    opt_out_keywords = ["stop", "remove", "don't message", "dont message", "not interested", "unsubscribe", "no thanks", "wrong number", "don't whatsapp"]
    interested_keywords = ["yes", "send", "preview", "interested", "show me", "sure", "okay", "share", "send it", "want to see", "please send", "link"]
    
    # STEP 1: CHECK OPT-OUT FIRST
    is_opt_out = any(k in text_lower for k in opt_out_keywords)
    
    conn = get_connection()
    cursor = conn.cursor()
    
    if is_opt_out:
        cursor.execute("""
        UPDATE leads SET message_sent = 'Opted Out', reply_status = 'Opted Out', reply_text = ? WHERE phone LIKE ?
        """, (reply_text, f"%{phone[-10:]}%"))
        print(f"[REPLY CLASSIFIER] Lead {phone} opted out. Marked in DB.", flush=True)
        category_res = "Opted Out"
    else:
        # STEP 2: ONLY CHECK INTEREST IF NO OPT-OUT MATCHED
        is_interested = any(k in text_lower for k in interested_keywords)
        if is_interested:
            cursor.execute("""
            UPDATE leads SET reply_status = 'Interested', reply_text = ? WHERE phone LIKE ?
            """, (reply_text, f"%{phone[-10:]}%"))
            
            # Fetch business name for alert
            cursor.execute("SELECT name FROM leads WHERE phone LIKE ?", (f"%{phone[-10:]}%",))
            row = cursor.fetchone()
            biz_name = row['name'] if row else phone
            
            print(f"[REPLY CLASSIFIER] 🔥 WARM LEAD ALERT: {biz_name} ({phone}) replied with interest!", flush=True)
            send_telegram_alert(biz_name, phone, reply_text)
            category_res = "Interested"
        else:
            cursor.execute("""
            UPDATE leads SET reply_status = 'Question', reply_text = ? WHERE phone LIKE ?
            """, (reply_text, f"%{phone[-10:]}%"))
            category_res = "Question"
        
    conn.commit()
    conn.close()
    sync_to_excel()
    return category_res

def update_followup(lead_id, stage, date_str):
    conn = get_connection()
    cursor = conn.cursor()
    if stage == 1:
        cursor.execute("UPDATE leads SET followup_stage = 1, followup_1_date = ? WHERE id = ?", (date_str, lead_id))
    elif stage == 2:
        cursor.execute("UPDATE leads SET followup_stage = 2, followup_2_date = ? WHERE id = ?", (date_str, lead_id))
    elif stage == 3:
        cursor.execute("UPDATE leads SET followup_stage = 3, followup_3_date = ? WHERE id = ?", (date_str, lead_id))
    conn.commit()
    conn.close()
    sync_to_excel()

def get_stats():
    conn = get_connection()
    cursor = conn.cursor()
    
    cursor.execute("SELECT COUNT(*) as total FROM leads")
    total = cursor.fetchone()['total']
    
    cursor.execute("SELECT COUNT(*) as sent FROM leads WHERE message_sent = 'Yes'")
    sent = cursor.fetchone()['sent']
    
    cursor.execute("SELECT COUNT(*) as pending FROM leads WHERE message_sent = 'No'")
    pending = cursor.fetchone()['pending']
    
    cursor.execute("SELECT COUNT(*) as interested FROM leads WHERE reply_status = 'Interested'")
    interested = cursor.fetchone()['interested']

    cursor.execute("SELECT COUNT(*) as opted_out FROM leads WHERE message_sent = 'Opted Out' OR reply_status = 'Opted Out'")
    opted_out = cursor.fetchone()['opted_out']
    
    cursor.execute("SELECT COUNT(*) as failed FROM leads WHERE message_sent IN ('Invalid Phone', 'Not on WhatsApp')")
    failed = cursor.fetchone()['failed']
    
    cursor.execute("SELECT category, COUNT(*) as cnt FROM leads GROUP BY category")
    cats = {row['category']: row['cnt'] for row in cursor.fetchall()}
    
    conn.close()
    return {
        "total": total,
        "sent": sent,
        "pending": pending,
        "interested": interested,
        "opted_out": opted_out,
        "failed": failed,
        "categories": cats
    }

if __name__ == "__main__":
    init_db()
    print("[DB] Upgraded database with Telegram Push, Priority Classification & Cooldown Guard.", flush=True)
