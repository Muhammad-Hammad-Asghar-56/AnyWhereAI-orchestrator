import os, secrets
from contextlib import asynccontextmanager
from dotenv import load_dotenv
from fastapi import FastAPI, Depends, Header, HTTPException
from pydantic import BaseModel, Field
from slack_sdk import WebClient
from slack_sdk.socket_mode import SocketModeClient
from slack_sdk.socket_mode.response import SocketModeResponse
from board import Board
from models import ROOT, settings

load_dotenv(ROOT/".env")
env = os.environ
web = WebClient(token=env.get("SLACK_BOT_TOKEN"))
socket = None
CHANNEL_ID = settings()["slack_channel_id"].strip()
MENTION = "<@" + settings()["slack_bot_id"] + ">"

def target():
    return CHANNEL_ID

def deliver(src, task, text):
    if not target() or src["channel"] != target():
        raise PermissionError("Outside Agentic Hub")
    for offset in range(0,len(text),3000):
        web.chat_postMessage(channel=src["channel"],thread_ts=src["thread"],
                              text=text[offset:offset+3000],mrkdwn=False,unfurl_links=False,unfurl_media=False)

def slack(payload):
    e = payload.get("event",{})
    channel = target()
    if (payload.get("team_id") != env["SLACK_TEAM"] or e.get("user") != env["SLACK_USER"]
        or not channel or e.get("channel") != channel
        or e.get("type") not in ("message","app_mention") or e.get("bot_id")
        or e.get("channel_type","channel") not in ("channel","group") or not e.get("ts")
        or e.get("subtype") or not e.get("text","").strip()):
        return
    src = dict(channel=e["channel"],thread=e.get("thread_ts") or e["ts"])
    text = e["text"].strip().removeprefix(MENTION).strip()
    if not text:
        return
    immediate = board.command(text, e["user"]) if text != "ping" or board.paused else None
    if immediate:
        deliver(src,None,immediate)
    else:
        return board.submit(text,src,"slack:"+channel+":"+e["ts"])

def receive(client,req):
    client.send_socket_mode_response(SocketModeResponse(envelope_id=req.envelope_id))
    if req.type=="events_api":
        slack(req.payload)

@asynccontextmanager
async def lifespan(app):
    global board,socket
    (ROOT/"data").mkdir(exist_ok=True)
    board = Board(ROOT/"data/hub.db",settings()["parallel"],deliver)
    if env.get("SLACK_APP_TOKEN") and not env.get("HUB_OFFLINE"):
        socket = SocketModeClient(app_token=env["SLACK_APP_TOKEN"],web_client=web)
        socket.socket_mode_request_listeners.append(receive)
        socket.connect()
    yield
    if socket:
        socket.close()
    board.close()

app = FastAPI(lifespan=lifespan)

def auth(authorization:str=Header("")):
    if not secrets.compare_digest(authorization,"Bearer "+env["HUB_TOKEN"]):
        raise HTTPException(401)

class Job(BaseModel):
    goal: str = Field(min_length=1,max_length=16000,pattern=r"\S")
    event: str | None = None

@app.get("/health")
def health():
    return dict(provider=settings()["provider"],slack=bool(socket and socket.is_connected()),
                slack_channel_id=target() or None, whatsapp=False)

@app.post("/tasks",dependencies=[Depends(auth)])
def submit(job:Job):
    raise HTTPException(403,"Submit tasks in Agentic Hub on Slack")

@app.get("/tasks/{task}",dependencies=[Depends(auth)])
def read(task:str):
    row = board.get(task)
    if not row:
        raise HTTPException(404)
    return row

@app.post("/tasks/{task}/cancel",dependencies=[Depends(auth)])
def cancel(task:str):
    return {"cancelled":board.change(task,"cancelled")}

