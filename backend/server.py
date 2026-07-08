from dotenv import load_dotenv
from pathlib import Path

ROOT_DIR = Path(__file__).parent
load_dotenv(ROOT_DIR / '.env')

import os  # noqa: E402
import logging  # noqa: E402

from fastapi import FastAPI, APIRouter  # noqa: E402
from starlette.middleware.cors import CORSMiddleware  # noqa: E402

from database import db, client  # noqa: E402
from seed import seed_all  # noqa: E402
from routes_auth import router as auth_router  # noqa: E402
from routes_users import router as users_router  # noqa: E402
from routes_practices import router as practices_router  # noqa: E402
from routes_contacts import router as contacts_router  # noqa: E402
from routes_calls import router as calls_router  # noqa: E402
from routes_tasks import router as tasks_router  # noqa: E402
from routes_notifications import router as notifications_router  # noqa: E402
from routes_dashboard import router as dashboard_router  # noqa: E402
from routes_appointments import router as appointments_router  # noqa: E402
from routes_calendar import router as calendar_router  # noqa: E402
from routes_kb import router as kb_router  # noqa: E402
from routes_scripts import router as scripts_router  # noqa: E402
from routes_outbound import router as outbound_router  # noqa: E402
from routes_whatsapp import router as whatsapp_router  # noqa: E402

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

app = FastAPI(
    title="Practice Suite AI Receptionist",
    version="0.2.0",
    openapi_url="/api/openapi.json",
    docs_url="/api/docs",
)

api_router = APIRouter(prefix="/api")


@api_router.get("/")
async def root():
    return {"message": "Practice Suite AI Receptionist API", "phase": 1}


api_router.include_router(auth_router)
api_router.include_router(users_router)
api_router.include_router(practices_router)
api_router.include_router(contacts_router)
api_router.include_router(calls_router)
api_router.include_router(tasks_router)
api_router.include_router(notifications_router)
api_router.include_router(dashboard_router)
api_router.include_router(appointments_router)
api_router.include_router(calendar_router)
api_router.include_router(kb_router)
api_router.include_router(scripts_router)
api_router.include_router(outbound_router)
api_router.include_router(whatsapp_router)

app.include_router(api_router)

app.add_middleware(
    CORSMiddleware,
    allow_credentials=True,
    allow_origins=os.environ.get('CORS_ORIGINS', '*').split(','),
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.on_event("startup")
async def startup():
    await db.users.create_index("email", unique=True)
    await db.login_attempts.create_index("identifier")
    await db.contacts.create_index([("practice_id", 1), ("email_lower", 1)])
    await db.contacts.create_index([("practice_id", 1), ("phone_normalized", 1)])
    await db.calls.create_index([("practice_id", 1), ("created_at", -1)])
    await db.audit_logs.create_index([("practice_id", 1), ("timestamp", -1)])
    await db.tasks.create_index([("practice_id", 1), ("status", 1)])
    await db.tasks.create_index("source_call_id")
    await db.notifications.create_index([("user_id", 1), ("read", 1), ("created_at", -1)])
    await db.appointments.create_index([("practice_id", 1), ("start", 1)])
    await db.appointments.create_index([("staff_id", 1), ("start", 1)])
    await db.staff_availability.create_index([("practice_id", 1), ("staff_id", 1)])
    await db.availability_blocks.create_index([("practice_id", 1), ("date", 1)])
    await db.kb_articles.create_index([("practice_id", 1), ("status", 1)])
    await db.kb_article_versions.create_index([("article_id", 1), ("version", -1)])
    await db.scripts.create_index("practice_id")
    await db.rules.create_index([("practice_id", 1), ("priority_order", 1)])
    await db.campaigns.create_index([("practice_id", 1), ("created_at", -1)])
    await db.wa_conversations.create_index([("practice_id", 1), ("last_message_at", -1)])
    await db.wa_templates.create_index("practice_id")
    await db.calls.create_index("campaign_id")
    await seed_all(db)


@app.on_event("shutdown")
async def shutdown_db_client():
    client.close()
