import base64
import json
import os
import uuid
import logging
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel
from typing import Optional, Any
from google.adk.events.event import Event
from google.adk.events.request_input import RequestInput
from google.adk.runners import Runner
from google.adk.sessions import InMemorySessionService
from google.genai import types
from dotenv import load_dotenv

from expense_agent.agent import root_agent

# Load environment variables
load_dotenv()

# Setup standard python logging for console logs
logging.basicConfig(level=logging.INFO, format="%(asctime)s - %(name)s - %(levelname)s - %(message)s")
logger = logging.getLogger("expense_agent")

# Configure Telemetry: Set otel_to_cloud=False (disable cloud exporting)
os.environ["GOOGLE_CLOUD_AGENT_ENGINE_ENABLE_TELEMETRY"] = "false"

app = FastAPI(title="Ambient Expense Approval Agent Service")

# Use InMemorySessionService for local testing
session_service = InMemorySessionService()
runner = Runner(agent=root_agent, session_service=session_service, app_name="expense_agent")

class PubSubMessage(BaseModel):
    """Inner message payload from a Pub/Sub push subscription."""
    data: Optional[str] = None
    messageId: Optional[str] = None
    attributes: Optional[dict[str, str]] = None

class PubSubEnvelope(BaseModel):
    """Pub/Sub push subscription request envelope."""
    message: PubSubMessage
    subscription: Optional[str] = None

def normalize_subscription(subscription: str) -> str:
    """Normalizes fully-qualified subscription paths down to the short name.
    
    Example: 'projects/p/subscriptions/my-sub' -> 'my-sub'
    """
    if not subscription:
        return "default-subscription"
    return subscription.split("/")[-1]

@app.post("/")
@app.post("/apps/expense_agent/trigger/pubsub")
async def handle_pubsub(envelope: PubSubEnvelope):
    """Webhook endpoint accepting Pub/Sub push messages."""
    sub_name = normalize_subscription(envelope.subscription)
    session_id = envelope.message.messageId or str(uuid.uuid4())
    
    logger.info(f"Received Pub/Sub trigger for subscription: {sub_name} (session: {session_id})")
    
    # Ensure the session is created in the session service first
    session = await session_service.get_session(
        app_name="expense_agent",
        user_id=sub_name,
        session_id=session_id,
    )
    if not session:
        session = await session_service.create_session(
            app_name="expense_agent",
            user_id=sub_name,
            session_id=session_id,
        )
    
    # Send the raw envelope directly into the workflow to match agent.py parse_expense expectations
    raw_payload = envelope.model_dump()
    user_message = types.Content(
        role="user",
        parts=[types.Part.from_text(text=json.dumps(raw_payload))]
    )
    
    events = []
    try:
        async for event in runner.run_async(
            user_id=sub_name,
            session_id=session_id,
            new_message=user_message,
        ):
            events.append(event)
            # Use standard logging for console logs
            if event.content and event.content.parts:
                for part in event.content.parts:
                    if part.text:
                        logger.info(f"[Agent Event] {part.text}")
            if event.output is not None:
                logger.info(f"[Node Output] {event.author}: {event.output}")
    except Exception as e:
        logger.error(f"Error executing workflow: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e))
        
    is_paused = False
    for event in events:
        if isinstance(event, RequestInput):
            is_paused = True
            break
        if event.content and event.content.parts:
            for part in event.content.parts:
                if part.function_call and part.function_call.name == 'adk_request_input':
                    is_paused = True
                    break
            if is_paused:
                break

    if is_paused:
        return {
            "status": "paused",
            "session_id": session_id,
            "message": "Expense requires manager approval."
        }
    else:
        return {
            "status": "completed",
            "session_id": session_id,
            "message": "Expense approved."
        }

class ResumeRequest(BaseModel):
    decision: str

@app.post("/resume/{session_id}")
async def resume_workflow(session_id: str, req: ResumeRequest):
    """Webhook endpoint to resume an interrupted workflow decision (Approve/Reject)."""
    logger.info(f"Resuming session {session_id} with decision: {req.decision}")
    
    # Locate the original user_id for the given session_id
    app_sessions = session_service.sessions.get("expense_agent", {})
    found_user_id = None
    for user_id, sessions in app_sessions.items():
        if session_id in sessions:
            found_user_id = user_id
            break
            
    if not found_user_id:
        raise HTTPException(status_code=404, detail=f"Session not found: {session_id}")
        
    resume_message = types.Content(
        role="user",
        parts=[
            types.Part(
                function_response=types.FunctionResponse(
                    name="adk_request_input",
                    id="approval_decision",
                    response={"result": req.decision}
                )
            )
        ]
    )
    
    events = []
    try:
        async for event in runner.run_async(
            user_id=found_user_id,
            session_id=session_id,
            new_message=resume_message,
        ):
            events.append(event)
            if event.content and event.content.parts:
                for part in event.content.parts:
                    if part.text:
                        logger.info(f"[Agent Event] {part.text}")
            if event.output is not None:
                logger.info(f"[Node Output] {event.author}: {event.output}")
    except Exception as e:
        logger.error(f"Error resuming workflow: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e))
        
    outcome = None
    for event in events:
        if event.output and isinstance(event.output, dict) and "status" in event.output:
            outcome = event.output
            
    return {"status": "success", "outcome": outcome}
