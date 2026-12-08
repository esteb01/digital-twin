from fastapi import FastAPI, Header, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from pydantic import BaseModel
import os
from dotenv import load_dotenv
from typing import Optional, List, Dict, Iterator
import json
import uuid
from datetime import datetime
import boto3
from botocore.exceptions import ClientError
from context import prompt
import observability
from greetings import greeting_reply
from guard import is_prompt_extraction, refusal_for
from lang import detect_language, language_instruction
import ratelimit
from agents import specialist_instructions
from rag import format_context, retrieve, sources_payload
from router import classify, source_type_for_intent
from tools import extract_visitor_contact, run_tools, summarize_visitor_session

load_dotenv()

app = FastAPI()

INFERENCE_CONFIG = {"maxTokens": 800, "temperature": 0.7, "topP": 0.9}

# Function URL attaches CORS. Local uvicorn still needs the middleware.
_on_lambda = bool(os.getenv("AWS_LAMBDA_FUNCTION_NAME") or os.getenv("AWS_LAMBDA_EXEC_WRAPPER"))
if not _on_lambda:
    origins = os.getenv("CORS_ORIGINS", "http://localhost:3000").split(",")
    app.add_middleware(
        CORSMiddleware,
        allow_origins=origins,
        allow_credentials=False,
        allow_methods=["GET", "POST", "OPTIONS"],
        allow_headers=["*"],
    )

AWS_REGION = os.getenv("AWS_REGION") or os.getenv("DEFAULT_AWS_REGION") or "eu-west-3"
bedrock_client = boto3.client(service_name="bedrock-runtime", region_name=AWS_REGION)

BEDROCK_MODEL_ID = os.getenv("BEDROCK_MODEL_ID", "eu.amazon.nova-lite-v1:0")

USE_S3 = os.getenv("USE_S3", "false").lower() == "true"
S3_BUCKET = os.getenv("S3_BUCKET", "")
MEMORY_DIR = os.getenv("MEMORY_DIR", "../memory")

if USE_S3:
    s3_client = boto3.client("s3")


class ChatRequest(BaseModel):
    message: str
    session_id: Optional[str] = None


class Source(BaseModel):
    title: str
    source: str
    source_type: str


class ChatResponse(BaseModel):
    response: str
    session_id: str
    sources: List[Source] = []
    intent: Optional[str] = None


def get_memory_path(session_id: str) -> str:
    return f"{session_id}.json"


def _empty_store() -> Dict:
    return {"messages": [], "pending_notify": False, "pending_excerpt": ""}


def _normalize_store(raw) -> Dict:
    if isinstance(raw, list):
        return {
            "messages": [m for m in raw if m.get("role") in ("user", "assistant")],
            "pending_notify": False,
            "pending_excerpt": "",
        }
    if isinstance(raw, dict):
        messages = raw.get("messages") or []
        if not isinstance(messages, list):
            messages = []
        return {
            "messages": [m for m in messages if isinstance(m, dict) and m.get("role") in ("user", "assistant")],
            "pending_notify": bool(raw.get("pending_notify")),
            "pending_excerpt": raw.get("pending_excerpt") or "",
        }
    return _empty_store()


def load_store(session_id: str) -> Dict:
    if USE_S3:
        try:
            response = s3_client.get_object(Bucket=S3_BUCKET, Key=get_memory_path(session_id))
            return _normalize_store(json.loads(response["Body"].read().decode("utf-8")))
        except ClientError as e:
            code = e.response["Error"]["Code"]
            if code in ("NoSuchKey", "AccessDenied", "403"):
                return _empty_store()
            raise
    file_path = os.path.join(MEMORY_DIR, get_memory_path(session_id))
    if os.path.exists(file_path):
        with open(file_path, "r", encoding="utf-8") as f:
            return _normalize_store(json.load(f))
    return _empty_store()


def save_store(session_id: str, store: Dict):
    payload = {
        "messages": store.get("messages") or [],
        "pending_notify": bool(store.get("pending_notify")),
        "pending_excerpt": store.get("pending_excerpt") or "",
    }
    if USE_S3:
        s3_client.put_object(
            Bucket=S3_BUCKET,
            Key=get_memory_path(session_id),
            Body=json.dumps(payload, indent=2),
            ContentType="application/json",
        )
        return
    os.makedirs(MEMORY_DIR, exist_ok=True)
    file_path = os.path.join(MEMORY_DIR, get_memory_path(session_id))
    with open(file_path, "w", encoding="utf-8") as f:
        json.dump(payload, f, indent=2)


ASK_CONTACT_NOTE = (
    "The visitor wants Esteban contacted but gave no email or LinkedIn. "
    "Do not claim you notified anyone. Ask how they want to be reached "
    "(email address or LinkedIn URL). You may still share Esteban's email "
    "and LinkedIn as a backup."
)


def _bedrock_messages(conversation: List[Dict], user_message: str) -> List[Dict]:
    messages = []
    for msg in conversation[-20:]:
        role = msg.get("role")
        if role not in ("user", "assistant"):
            continue
        messages.append({"role": role, "content": [{"text": msg["content"]}]})
    messages.append({"role": "user", "content": [{"text": user_message}]})
    return messages


def _raise_bedrock(error: ClientError) -> None:
    error_code = error.response["Error"]["Code"]
    if error_code == "ValidationException":
        raise HTTPException(status_code=400, detail="Invalid message format for Bedrock")
    if error_code == "AccessDeniedException":
        raise HTTPException(status_code=403, detail="Access denied to Bedrock model")
    raise HTTPException(status_code=500, detail=f"Bedrock error: {str(error)}")


def call_bedrock(conversation: List[Dict], user_message: str, specialist_block: str) -> tuple[str, Dict]:
    """Return the answer and Bedrock's token usage."""
    try:
        response = bedrock_client.converse(
            modelId=BEDROCK_MODEL_ID,
            system=[{"text": f"{prompt()}\n\n{specialist_block}"}],
            messages=_bedrock_messages(conversation, user_message),
            inferenceConfig=INFERENCE_CONFIG,
        )
        return response["output"]["message"]["content"][0]["text"], response.get("usage") or {}
    except ClientError as e:
        _raise_bedrock(e)


def iter_bedrock_text(
    conversation: List[Dict], user_message: str, specialist_block: str, usage: Optional[Dict] = None
) -> Iterator[str]:
    """Yield answer text; fill `usage` with token counts from the stream's metadata event."""
    try:
        response = bedrock_client.converse_stream(
            modelId=BEDROCK_MODEL_ID,
            system=[{"text": f"{prompt()}\n\n{specialist_block}"}],
            messages=_bedrock_messages(conversation, user_message),
            inferenceConfig=INFERENCE_CONFIG,
        )
    except ClientError as e:
        _raise_bedrock(e)
    for event in response["stream"]:
        if usage is not None and "metadata" in event:
            usage.update(event["metadata"].get("usage") or {})
        delta = event.get("contentBlockDelta", {}).get("delta", {})
        text = delta.get("text")
        if text:
            yield text


def client_ip(http_request: Optional[Request]) -> Optional[str]:
    """First hop of X-Forwarded-For (set by the Lambda Function URL), else the socket peer."""
    if http_request is None:
        return None
    forwarded = http_request.headers.get("x-forwarded-for", "")
    if forwarded:
        return forwarded.split(",")[0].strip()
    return http_request.client.host if http_request.client else None


def guarded_turn(request: ChatRequest, ip: Optional[str] = None, eval_traffic: bool = False) -> Optional[Dict]:
    """Answer over-long messages, rate-limited visitors, prompt-extraction attempts
    and bare greetings without calling the model."""
    spanish = detect_language(request.message) == "es"
    if len(request.message) > ratelimit.MAX_CHARS:
        reply, intent = (ratelimit.TOO_LONG_ES if spanish else ratelimit.TOO_LONG_EN), "too_long"
    elif not eval_traffic and not ratelimit.allow(ip):
        reply, intent = (ratelimit.LIMIT_ES if spanish else ratelimit.LIMIT_EN), "rate_limited"
        print("ratelimit: visitor over the hourly limit")
    elif is_prompt_extraction(request.message):
        reply, intent = refusal_for(request.message), "guard"
        print("guard: refused a prompt-extraction request")
    else:
        reply, intent = greeting_reply(request.message), "greeting"
        if reply is None:
            return None
    session_id = request.session_id or str(uuid.uuid4())
    store = load_store(session_id)
    return {
        "session_id": session_id,
        "store": store,
        "conversation": store["messages"],
        "specialist_block": "",
        "sources": [],
        "intent": intent,
        "reply": reply,
    }


def prepare_turn(request: ChatRequest, ip: Optional[str] = None, eval_traffic: bool = False) -> Dict:
    guarded = guarded_turn(request, ip, eval_traffic)
    if guarded:
        return guarded
    session_id = request.session_id or str(uuid.uuid4())
    store = load_store(session_id)
    conversation = store["messages"]

    routed = classify(request.message)
    source_type = source_type_for_intent(routed["intent"])
    if routed["intent"] == "other":
        source_type = "other"
    chunks = retrieve(
        request.message,
        top_k=5,
        source_type=source_type,
    )
    if not chunks:
        chunks = retrieve(request.message, top_k=5)

    contact = extract_visitor_contact(request.message)
    fresh_notify = bool(routed.get("notify")) or "notify_owner" in routed["tools"]
    pending = bool(store.get("pending_notify"))
    tools = [name for name in routed["tools"] if name != "notify_owner"]
    if (fresh_notify or pending) and contact:
        tools.append("notify_owner")
        excerpt = store.get("pending_excerpt") or request.message
        if store.get("pending_excerpt") and store["pending_excerpt"] != request.message:
            excerpt = f"{store['pending_excerpt']}\n{request.message}"
        prior = [m.get("content") or "" for m in conversation if m.get("role") == "user"]
        briefing = summarize_visitor_session(prior + [request.message])
        tool_notes = run_tools(
            tools,
            excerpt,
            visitor_excerpt=excerpt,
            briefing=briefing,
        )
        store["pending_notify"] = False
        store["pending_excerpt"] = ""
    elif fresh_notify and not contact:
        other_notes = run_tools(tools, request.message)
        tool_notes = ASK_CONTACT_NOTE if not other_notes else f"{ASK_CONTACT_NOTE}\n\n{other_notes}"
        store["pending_notify"] = True
        store["pending_excerpt"] = store.get("pending_excerpt") or request.message
    else:
        tool_notes = run_tools(tools, request.message)

    specialist_block = specialist_instructions(
        routed["intent"],
        format_context(chunks),
        tool_notes,
    )
    specialist_block = f"{specialist_block}\n\n{language_instruction(request.message)}"
    return {
        "session_id": session_id,
        "store": store,
        "conversation": conversation,
        "specialist_block": specialist_block,
        "sources": sources_payload(chunks),
        "intent": routed["intent"],
    }


def persist_turn(turn: Dict, user_message: str, assistant_response: str) -> None:
    conversation = turn["conversation"]
    conversation.append(
        {"role": "user", "content": user_message, "timestamp": datetime.now().isoformat()}
    )
    conversation.append(
        {
            "role": "assistant",
            "content": assistant_response,
            "timestamp": datetime.now().isoformat(),
            "sources": turn["sources"],
            "intent": turn["intent"],
        }
    )
    turn["store"]["messages"] = conversation
    save_store(turn["session_id"], turn["store"])


def trace_turn(turn: Dict, message: str, response: str, usage: Dict, started: datetime, is_eval: bool) -> None:
    observability.record_turn(
        session_id=turn["session_id"],
        message=message,
        response=response,
        intent=turn["intent"],
        sources=turn["sources"],
        model=None if turn.get("reply") else BEDROCK_MODEL_ID,
        usage=usage,
        started=started,
        ended=datetime.now(),
        tags=["eval"] if is_eval else ["visitor"],
    )


def _sse(payload: Dict) -> str:
    return f"data: {json.dumps(payload, ensure_ascii=False)}\n\n"


@app.get("/")
async def root():
    return {
        "message": "AI Digital Twin API (Powered by AWS Bedrock)",
        "memory_enabled": True,
        "storage": "S3" if USE_S3 else "local",
        "ai_model": BEDROCK_MODEL_ID,
        "rag": os.getenv("RAG_ENABLED", "true"),
    }


@app.get("/health")
async def health_check():
    return {
        "status": "healthy",
        "use_s3": USE_S3,
        "bedrock_model": BEDROCK_MODEL_ID,
        "rag_enabled": os.getenv("RAG_ENABLED", "true"),
        "vector_index": os.getenv("S3_VECTOR_INDEX", ""),
    }


@app.post("/chat", response_model=ChatResponse)
async def chat(request: ChatRequest, http_request: Request, x_twin_eval: Optional[str] = Header(default=None)):
    eval_traffic = ratelimit.is_eval(x_twin_eval)
    try:
        started = datetime.now()
        turn = prepare_turn(request, client_ip(http_request), eval_traffic)
        if turn.get("reply"):
            assistant_response, usage = turn["reply"], {}
        else:
            assistant_response, usage = call_bedrock(
                turn["conversation"],
                request.message,
                turn["specialist_block"],
            )
        persist_turn(turn, request.message, assistant_response)
        trace_turn(turn, request.message, assistant_response, usage, started, eval_traffic)
        return ChatResponse(
            response=assistant_response,
            session_id=turn["session_id"],
            sources=turn["sources"],
            intent=turn["intent"],
        )
    except HTTPException:
        raise
    except Exception as e:
        print(f"Error in chat endpoint: {str(e)}")
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/chat/stream")
async def chat_stream(request: ChatRequest, http_request: Request, x_twin_eval: Optional[str] = Header(default=None)):
    started = datetime.now()
    eval_traffic = ratelimit.is_eval(x_twin_eval)
    try:
        turn = prepare_turn(request, client_ip(http_request), eval_traffic)
    except HTTPException:
        raise
    except Exception as e:
        print(f"Error preparing stream: {str(e)}")
        raise HTTPException(status_code=500, detail=str(e))

    def generate() -> Iterator[str]:
        parts: List[str] = []
        usage: Dict = {}
        try:
            chunks = [turn["reply"]] if turn.get("reply") else iter_bedrock_text(
                turn["conversation"],
                request.message,
                turn["specialist_block"],
                usage=usage,
            )
            for text in chunks:
                parts.append(text)
                yield _sse({"text": text})
            persist_turn(turn, request.message, "".join(parts))
            trace_turn(turn, request.message, "".join(parts), usage, started, eval_traffic)
            yield _sse(
                {
                    "done": True,
                    "session_id": turn["session_id"],
                    "sources": turn["sources"],
                    "intent": turn["intent"],
                }
            )
        except HTTPException as exc:
            yield _sse({"error": exc.detail})
        except Exception as exc:
            print(f"Error in chat stream: {str(exc)}")
            yield _sse({"error": str(exc)})

    return StreamingResponse(
        generate(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(app, host="0.0.0.0", port=8000)
