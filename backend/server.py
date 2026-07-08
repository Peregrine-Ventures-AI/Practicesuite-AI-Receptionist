from fastapi import FastAPI, APIRouter, HTTPException
from dotenv import load_dotenv
from starlette.middleware.cors import CORSMiddleware
from motor.motor_asyncio import AsyncIOMotorClient
import os
import logging
from pathlib import Path
from typing import List

ROOT_DIR = Path(__file__).parent
load_dotenv(ROOT_DIR / '.env')

from models import SimulateCallRequest, CallRecord  # noqa: E402
from practice_config import DEFAULT_PRACTICE  # noqa: E402
from call_pipeline import CallSimulationPipeline, PipelineError  # noqa: E402

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

# MongoDB connection
mongo_url = os.environ['MONGO_URL']
client = AsyncIOMotorClient(mongo_url)
db = client[os.environ['DB_NAME']]

# LLM call simulation pipeline (voice-provider-agnostic service layer)
pipeline = CallSimulationPipeline(
    api_key=os.environ['EMERGENT_LLM_KEY'],
    provider=os.environ['LLM_PROVIDER'],
    model=os.environ['LLM_MODEL'],
    practice=DEFAULT_PRACTICE,
)

app = FastAPI(
    title="Practice Suite AI Receptionist",
    version="0.1.0",
    openapi_url="/api/openapi.json",
    docs_url="/api/docs",
)

api_router = APIRouter(prefix="/api")


@api_router.get("/")
async def root():
    return {"message": "Practice Suite AI Receptionist API", "phase": 0}


@api_router.post("/simulate/call", response_model=CallRecord)
async def simulate_call(req: SimulateCallRequest):
    try:
        analysis = await pipeline.simulate(req)
    except PipelineError as e:
        raise HTTPException(status_code=502, detail=str(e))

    record = CallRecord(
        **analysis.model_dump(),
        scenario=req.scenario,
        caller_name=req.caller_name,
        caller_phone=req.caller_phone,
        direction=req.direction,
    )
    doc = record.model_dump(mode="json")
    await db.calls.insert_one(dict(doc))
    return record


@api_router.get("/calls", response_model=List[CallRecord])
async def list_calls(limit: int = 50):
    docs = await db.calls.find({}, {"_id": 0}).sort("created_at", -1).to_list(min(limit, 200))
    return [CallRecord.model_validate(d) for d in docs]


@api_router.get("/calls/{call_id}", response_model=CallRecord)
async def get_call(call_id: str):
    doc = await db.calls.find_one({"id": call_id}, {"_id": 0})
    if not doc:
        raise HTTPException(status_code=404, detail="Call not found")
    return CallRecord.model_validate(doc)


app.include_router(api_router)

app.add_middleware(
    CORSMiddleware,
    allow_credentials=True,
    allow_origins=os.environ.get('CORS_ORIGINS', '*').split(','),
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.on_event("shutdown")
async def shutdown_db_client():
    client.close()
