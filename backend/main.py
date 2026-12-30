from fastapi import FastAPI, BackgroundTasks, HTTPException
from fastapi.responses import FileResponse
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from typing import Optional
import subprocess
import os
import json
import sys
import psutil
import database

app = FastAPI(title="Lead Generation & Outreach Automation API")

# Allow CORS for React frontend
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

STATUS_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "automation_status.json")

# Ensure database table exists on startup
@app.on_event("startup")
def startup_db_init():
    database.init_db()

def kill_stale_chrome():
    """Kill any Chrome/Chromium processes holding the WhatsApp session lock."""
    killed = 0
    for proc in psutil.process_iter(['pid', 'name', 'cmdline']):
        try:
            name = proc.info.get('name', '') or ''
            cmdline = ' '.join(proc.info.get('cmdline') or [])
            if ('chrome' in name.lower() or 'chromium' in name.lower()) and 'whatsapp_session' in cmdline:
                proc.kill()
                killed += 1
        except Exception:
            pass
    if killed:
        print(f"[CLEANUP] Killed {killed} stale Chrome process(es) holding session lock.", flush=True)
    import time
    time.sleep(1.5)

def update_status(task_name, status, message=""):
    try:
        data = {}
        if os.path.exists(STATUS_FILE):
            with open(STATUS_FILE, "r") as f:
                data = json.load(f)
        
        data[task_name] = {"status": status, "message": message}
        with open(STATUS_FILE, "w") as f:
            json.dump(data, f)
    except Exception as e:
        print(f"Error updating status: {e}")

@app.get("/health")
async def health_check():
    return {"status": "online", "message": "Backend API server is running smoothly."}

@app.get("/status")
async def get_status():
    data = {"scraper": {"status": "idle", "message": "Ready"},
            "whatsapp_setup": {"status": "idle", "message": "Ready"},
            "outreach": {"status": "idle", "message": "Ready"},
            "followup": {"status": "idle", "message": "Ready"}}
    if os.path.exists(STATUS_FILE):
        try:
            with open(STATUS_FILE, "r") as f:
                file_data = json.load(f)
                data.update(file_data)
        except Exception:
            pass
    return data

@app.get("/stats")
async def get_stats():
    return database.get_stats()

@app.get("/leads")
async def get_leads(category: Optional[str] = "All", status: Optional[str] = "All", search: Optional[str] = ""):
    return database.get_all_leads(category=category, status=status, search=search)

@app.get("/replies")
async def get_replies():
    interested = database.get_all_leads(status="Interested")
    opted_out = database.get_all_leads(status="Opted Out")
    return {
        "interested": interested,
        "opted_out": opted_out,
        "interested_count": len(interested),
        "opted_out_count": len(opted_out)
    }

class IncomingReplyRequest(BaseModel):
    phone: str
    text: str

@app.post("/webhook/incoming-reply")
async def handle_incoming_reply(req: IncomingReplyRequest):
    category_res = database.classify_and_handle_reply(req.phone, req.text)
    return {
        "status": "success",
        "phone": req.phone,
        "classification": category_res,
        "text": req.text
    }

@app.get("/download-leads")
async def download_leads():
    database.sync_to_excel()
    file_path = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "leads", "doctors_nagpur.xlsx"))
    return FileResponse(
        path=file_path,
        filename="leads_outreach_database.xlsx",
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    )

class ScrapeRequest(BaseModel):
    category: str = "Doctor"
    city: str = "Nagpur"
    count: int = 50

@app.post("/run-scraper")
async def run_scraper(req: ScrapeRequest, background_tasks: BackgroundTasks):
    def scrape_task():
        update_status("scraper", "running", f"Scraping '{req.category}' in '{req.city}'...")
        log_file = os.path.join(os.path.dirname(__file__), "scraper.log")
        with open(log_file, "w", encoding="utf-8") as lf:
            res = subprocess.run(
                [sys.executable, "scraper.py", req.category, req.city, str(req.count)],
                cwd=os.path.dirname(__file__),
                stdout=lf,
                stderr=subprocess.STDOUT
            )
        if res.returncode == 0:
            update_status("scraper", "completed", f"Scraped '{req.category}' in {req.city} successfully.")
        else:
            update_status("scraper", "failed", "Scraper encountered an error. Check scraper.log.")

    background_tasks.add_task(scrape_task)
    return {"message": f"Scraper task started for {req.category} in {req.city}."}

@app.post("/setup-whatsapp")
async def setup_whatsapp(background_tasks: BackgroundTasks):
    def setup_task():
        update_status("whatsapp_setup", "running", "Waiting for QR scan in browser...")
        subprocess.run([sys.executable, "whatsapp_setup.py"], cwd=os.path.dirname(__file__))
        update_status("whatsapp_setup", "completed", "WhatsApp session saved.")

    background_tasks.add_task(setup_task)
    return {"message": "WhatsApp setup window opening..."}

class OutreachRequest(BaseModel):
    category: str = "All"
    limit: int = 15
    force: bool = False

@app.post("/run-outreach")
async def run_outreach(req: OutreachRequest, background_tasks: BackgroundTasks):
    if not req.force:
        passed, cooldown_msg = database.check_and_update_outreach_cooldown(cooldown_minutes=60)
        if not passed:
            update_status("outreach", "failed", cooldown_msg)
            raise HTTPException(status_code=429, detail=cooldown_msg)

    def outreach_task():
        update_status("outreach", "running", f"Safe outreach batch running for category '{req.category}' (Max 15 msgs)...")
        try:
            kill_stale_chrome()
            log_file = os.path.join(os.path.dirname(__file__), "outreach.log")
            with open(log_file, "w", encoding="utf-8") as lf:
                res = subprocess.run(
                    [sys.executable, "whatsapp_sender.py", req.category, str(req.limit)],
                    cwd=os.path.dirname(__file__),
                    stdout=lf,
                    stderr=subprocess.STDOUT
                )
            if res.returncode == 0:
                update_status("outreach", "completed", f"Safe outreach batch for '{req.category}' completed.")
            else:
                update_status("outreach", "failed", "Outreach error. Check backend/outreach.log.")
        except Exception as e:
            update_status("outreach", "failed", f"Error: {str(e)[:100]}")

    background_tasks.add_task(outreach_task)
    return {"message": f"Outreach batch started for {req.category}."}

@app.post("/run-followups")
async def run_followups(background_tasks: BackgroundTasks):
    def followup_task():
        update_status("followup", "running", "Opening WhatsApp... Sending follow-ups...")
        try:
            kill_stale_chrome()
            log_file = os.path.join(os.path.dirname(__file__), "followup.log")
            with open(log_file, "w", encoding="utf-8") as lf:
                res = subprocess.run(
                    [sys.executable, "whatsapp_followup.py"],
                    cwd=os.path.dirname(__file__),
                    stdout=lf,
                    stderr=subprocess.STDOUT
                )
            if res.returncode == 0:
                update_status("followup", "completed", "Daily follow-ups completed successfully.")
            else:
                update_status("followup", "failed", "Followup error. Check backend/followup.log.")
        except Exception as e:
            update_status("followup", "failed", f"Error: {str(e)[:100]}")

    background_tasks.add_task(followup_task)
    return {"message": "Follow-ups task started in background."}

@app.get("/followups-due")
def get_followups_due():
    try:
        from datetime import datetime, date
        leads = database.get_all_leads(status="Sent")
        today = date.today()
        count = 0
        
        def parse_date(date_str):
            if not date_str or str(date_str).strip() == 'N/A':
                return None
            try:
                cleaned = str(date_str).split(' ')[0].strip()
                return datetime.strptime(cleaned, "%Y-%m-%d").date()
            except Exception:
                return None

        for lead in leads:
            stage = lead.get('followup_stage', 0)
            sent_date_str = lead.get('sent_date', 'N/A')
            f1_date = parse_date(lead.get('followup_1_date', 'N/A'))
            f2_date = parse_date(lead.get('followup_2_date', 'N/A'))
            
            if stage == 0:
                d = parse_date(sent_date_str)
                if d and (today - d).days >= 3:
                    count += 1
            elif stage == 1:
                if f1_date and (today - f1_date).days >= 4:
                    count += 1
            elif stage == 2:
                if f2_date and (today - f2_date).days >= 3:
                    count += 1
        return {"count": count}
    except Exception as e:
        print(f"Error calculating followups due: {e}")
        return {"count": 0}

@app.get("/analytics")
def get_analytics():
    try:
        leads = database.get_all_leads()
        if not leads:
            return []
        import pandas as pd
        df = pd.DataFrame(leads)
        
        if 'date_scraped' not in df.columns:
            return []
        
        scraped_counts = df.groupby('date_scraped').size().reset_index(name='scraped')
        sent_df = df[df['message_sent'] == 'Yes']
        
        if not sent_df.empty and 'sent_date' in sent_df.columns:
            sent_counts = sent_df.groupby('sent_date').size().reset_index(name='sent')
        else:
            sent_counts = pd.DataFrame(columns=['sent_date', 'sent'])
            
        merged = pd.merge(scraped_counts, sent_counts, left_on='date_scraped', right_on='sent_date', how='outer')
        merged['Date'] = merged['date_scraped'].fillna(merged['sent_date'])
        merged = merged.fillna(0)
        merged = merged.sort_values('Date')
        merged = merged[merged['Date'] != 'N/A']
        
        return merged[['Date', 'scraped', 'sent']].to_dict(orient="records")
    except Exception as e:
        print(f"Failed to aggregate analytics: {e}")
        return []

if __name__ == "__main__":
    import uvicorn
    uvicorn.run("main:app", host="0.0.0.0", port=8000, reload=True)
