# Copyright 2026 Google LLC
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
#     https://www.apache.org/licenses/LICENSE-2.0
#
# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS,
# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
# See the License for the specific language governing permissions and
# limitations under the License.

import json
from unittest.mock import patch
import pytest

from google.adk.events.event import Event
from google.adk.events.request_input import RequestInput
from google.adk.runners import Runner
from google.adk.sessions import InMemorySessionService
from google.genai import types
from google.adk.agents import LlmAgent

from expense_agent.agent import root_agent, ExpenseReport, RiskAssessment


# Mock LLM agent run to avoid external API calls during tests
async def mock_llm_run(self, ctx):
    assessment = RiskAssessment(
        risk_score=7,
        risk_factors=["High amount", "First-time submitter"],
        explanation="Mocked risk review."
    )
    yield Event(output=assessment.model_dump(), state={"risk_assessment": assessment.model_dump()})


@pytest.mark.asyncio
async def test_expense_auto_approve() -> None:
    """Test that expenses under the threshold ($100) are automatically approved."""
    session_service = InMemorySessionService()
    session = await session_service.create_session(user_id="test_user", app_name="expense_agent")
    runner = Runner(agent=root_agent, session_service=session_service, app_name="expense_agent")

    expense_data = {
        "amount": 45.50,
        "submitter": "alice@example.com",
        "category": "Meals",
        "description": "Lunch with client",
        "date": "2026-06-20"
    }
    payload = {"data": expense_data}

    message = types.Content(
        role="user", parts=[types.Part.from_text(text=json.dumps(payload))]
    )

    events = []
    async for event in runner.run_async(
        new_message=message,
        user_id="test_user",
        session_id=session.id,
    ):
        events.append(event)

    assert len(events) > 0
    final_output = None
    for event in events:
        if event.output is not None:
            final_output = event.output

    assert final_output is not None
    assert final_output["status"] == "approved"
    assert "Auto-approved" in final_output["reason"]
    assert final_output["amount"] == 45.50
    assert final_output["submitter"] == "alice@example.com"


@pytest.mark.asyncio
async def test_expense_human_review_and_decision() -> None:
    """Test that expenses >= $100 require human review and pause/resume correctly."""
    session_service = InMemorySessionService()
    session = await session_service.create_session(user_id="test_user", app_name="expense_agent")
    runner = Runner(agent=root_agent, session_service=session_service, app_name="expense_agent")

    expense_data = {
        "amount": 150.00,
        "submitter": "bob@example.com",
        "category": "Travel",
        "description": "Hotel stay",
        "date": "2026-06-20"
    }
    payload = {"data": expense_data}

    message = types.Content(
        role="user", parts=[types.Part.from_text(text=json.dumps(payload))]
    )

    # Patch the LLM run method to use our mock
    with patch.object(LlmAgent, "_run_async_impl", mock_llm_run):
        # 1. Start the workflow - should yield RequestInput and pause
        events = []
        async for event in runner.run_async(
            new_message=message,
            user_id="test_user",
            session_id=session.id,
        ):
            events.append(event)

        # Confirm it paused and requested input
        request_input_event = None
        for event in events:
            if isinstance(event, RequestInput):
                request_input_event = event
            elif event.content and event.content.parts:
                for part in event.content.parts:
                    if part.function_call and part.function_call.name == 'adk_request_input':
                        request_input_event = event
                        break

        assert request_input_event is not None

        if isinstance(request_input_event, RequestInput):
            interrupt_id = request_input_event.interrupt_id
            message = request_input_event.message
        else:
            part = request_input_event.content.parts[0]
            interrupt_id = part.function_call.args.get("interruptId")
            message = part.function_call.args.get("message")

        assert interrupt_id == "approval_decision"
        assert "bob@example.com" in message

        # 2. Resume the workflow with the human decision (Approve)
        resume_message = types.Content(
            role="user",
            parts=[
                types.Part(
                    function_response=types.FunctionResponse(
                        name="adk_request_input",
                        id="approval_decision",
                        response={"result": "Approve"}
                    )
                )
            ]
        )
        
        resume_events = []
        async for event in runner.run_async(
            new_message=resume_message,
            user_id="test_user",
            session_id=session.id,
        ):
            resume_events.append(event)

        final_output = None
        for event in resume_events:
            if event.output is not None:
                final_output = event.output

        assert final_output is not None
        assert final_output["status"] == "approved"
        assert "Human decision: Approve" in final_output["reason"]
        assert final_output["amount"] == 150.00
        assert final_output["risk_assessment"]["risk_score"] == 7
