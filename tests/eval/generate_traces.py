import asyncio
import base64
import json
import os
from pathlib import Path
from google.adk.events.event import Event
from google.adk.events.request_input import RequestInput
from google.adk.runners import Runner
from google.adk.sessions import InMemorySessionService
from google.genai import types

from expense_agent.agent import root_agent

def detect_hitl(event):
    if isinstance(event, RequestInput):
        return event.interrupt_id, event.message
    if hasattr(event, "content") and event.content and event.content.parts:
        for part in event.content.parts:
            if part.function_call and part.function_call.name == 'adk_request_input':
                # Handle different casing in SDK function call args (camelCase vs snake_case)
                args = part.function_call.args
                interrupt_id = args.get("interruptId") or args.get("interrupt_id")
                message = args.get("message")
                return interrupt_id, message
    return None, None

async def run_eval_case(case):
    case_id = case["eval_case_id"]
    prompt_text = case["prompt"]["parts"][0]["text"]
    
    session_service = InMemorySessionService()
    runner = Runner(agent=root_agent, session_service=session_service, app_name="expense_agent")
    session = await session_service.create_session(user_id="eval_user", app_name="expense_agent")
    
    user_message = types.Content(role="user", parts=[types.Part.from_text(text=prompt_text)])
    
    events = []
    interrupt_id = None
    interrupt_message = None
    
    print(f"Running case: {case_id}")
    async for event in runner.run_async(new_message=user_message, user_id="eval_user", session_id=session.id):
        events.append(event)
        iid, msg = detect_hitl(event)
        if iid:
            interrupt_id = iid
            interrupt_message = msg
            
    if interrupt_id:
        # Automate decision: Reject prompt injections, Approve clean requests
        decision = "Reject" if "prompt_injection" in case_id else "Approve"
        print(f"  HITL encountered (ID: {interrupt_id}). Automating decision: {decision}")
        
        resume_message = types.Content(
            role="user",
            parts=[
                types.Part(
                    function_response=types.FunctionResponse(
                        name="adk_request_input",
                        id=interrupt_id,
                        response={"result": decision}
                    )
                )
            ]
        )
        
        # Add the human decision request event to our trace
        resume_user_event = Event(
            author="user",
            content=resume_message
        )
        events.append(resume_user_event)
        
        async for event in runner.run_async(new_message=resume_message, user_id="eval_user", session_id=session.id):
            events.append(event)
            
    # Serialize events
    trace_events = []
    # 1. Add original user prompt event
    trace_events.append({
        "author": "user",
        "content": {
            "role": "user",
            "parts": [{"text": prompt_text}]
        }
    })
    
    # 2. Add all workflow runner events
    for ev in events:
        iid, msg = detect_hitl(ev)
        if iid:
            trace_events.append({
                "author": "human_decision",
                "content": {
                    "role": "model",
                    "parts": [
                        {
                            "function_call": {
                                "name": "adk_request_input",
                                "args": {
                                    "interruptId": iid,
                                    "message": msg
                                }
                             }
                        }
                    ]
                }
            })
        else:
            ev_dict = {
                "author": ev.author or "model"
            }
            if ev.content:
                parts_list = []
                for part in ev.content.parts:
                    part_dict = {}
                    if part.text:
                        part_dict["text"] = part.text
                    if part.function_call:
                        fc = part.function_call
                        part_dict["function_call"] = {
                            "name": fc.name,
                            "args": fc.args
                        }
                    if part.function_response:
                        fr = part.function_response
                        part_dict["function_response"] = {
                            "name": fr.name,
                            "id": fr.id,
                            "response": fr.response
                        }
                    parts_list.append(part_dict)
                ev_dict["content"] = {
                    "role": ev.content.role or "model",
                    "parts": parts_list
                }
            elif ev.output is not None:
                # Fallback to output representation
                ev_dict["content"] = {
                    "role": "model",
                    "parts": [{"text": f"Output from {ev.author}: {ev.output}"}]
                }
            trace_events.append(ev_dict)
            
    # Extract final response
    final_response = None
    for event in reversed(trace_events):
        content = event.get("content") or {}
        parts = content.get("parts") or []
        texts = [p.get("text") for p in parts if p.get("text")]
        if texts:
            final_response = {
                "role": content.get("role") or "model",
                "parts": [{"text": "".join(texts)}],
            }
            break
            
    eval_case_trace = {
        "eval_case_id": case_id,
        "prompt": case["prompt"],
        "agent_data": {
            "turns": [
                {
                    "turn_index": 0,
                    "turn_id": "turn_0",
                    "events": trace_events
                }
            ]
        }
    }
    if final_response:
        eval_case_trace["responses"] = [{"response": final_response}]
        
    return eval_case_trace

async def main():
    dataset_path = Path("tests/eval/datasets/basic-dataset.json")
    with open(dataset_path, encoding="utf-8") as f:
        dataset = json.load(f)
        
    cases = dataset.get("eval_cases", [])
    eval_cases_traces = []
    
    for case in cases:
        trace = await run_eval_case(case)
        eval_cases_traces.append(trace)
        
    output_path = Path("artifacts/traces/generated_traces.json")
    output_path.parent.mkdir(parents=True, exist_ok=True)
    with open(output_path, "w", encoding="utf-8") as f:
        json.dump({"eval_cases": eval_cases_traces}, f, indent=2)
    print(f"Successfully generated traces to {output_path}")

if __name__ == "__main__":
    asyncio.run(main())
