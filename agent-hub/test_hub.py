import threading, time
from unittest.mock import Mock
import pytest
import main, models
from board import Board

def test_slack(tmp_path,monkeypatch):
    send=Mock()
    b=Board(tmp_path/"db",2,send)
    monkeypatch.setattr(main,"board",b,raising=False)
    monkeypatch.setenv("SLACK_USER","U")
    monkeypatch.setenv("SLACK_TEAM","T")
    p=dict(team_id="T",event_id="E",event=dict(type="message",user="X",text="ping",channel_type="im",channel="D",ts="2",thread_ts="1"))
    assert main.slack(p) is None
    p["event"]["user"]="U"
    monkeypatch.setattr(main,"target",lambda:"C123")
    assert main.slack(p) is None
    p["event"].update(channel_type="channel",channel="C999")
    assert main.slack(p) is None
    p["event"].update(channel="C123",user="X")
    assert main.slack(p) is None
    p["event"]["user"]="U"
    monkeypatch.setattr(main,"target",lambda:"")
    assert main.slack(p) is None
    monkeypatch.setattr(main,"target",lambda:"C123")
    task=main.slack(p)
    assert b.get(task)["answer"] == "pong"
    assert main.slack(p)==task
    p["event"].update(type="app_mention",text=main.MENTION+" ping")
    del p["event"]["channel_type"]
    p["event_id"]="another-event"
    assert main.slack(p)==task
    p["event"]["ts"]="3"
    assert b.get(main.slack(p))["answer"]=="pong"
    b.pool.shutdown()
    assert send.call_count == 2
    send.assert_any_call(dict(channel="C123",thread="1"),task,"pong")

def test_parallel(tmp_path,monkeypatch):
    gate=threading.Barrier(3,timeout=4)
    release=threading.Event()
    def work(prompt):
        gate.wait()
        release.wait(4)
        return "answer"
    monkeypatch.setattr(models,"complete",work)
    b=Board(tmp_path/"db",2,None)
    a,c,d=[b.submit("work") for i in range(3)]
    gate.wait()
    assert b.get(d)["status"]=="queued"
    assert b.change(d,"cancelled")
    release.set()
    b.pool.shutdown()
    assert [b.get(i)["status"] for i in (a,c,d)]==["done","done","cancelled"]

def test_recovery(tmp_path,monkeypatch):
    b=Board(tmp_path/"db",1,None)
    t=b.submit("ping")
    b.pool.shutdown()
    b.db.execute("UPDATE tasks SET status='running', attempts=0,goal='work'")
    b.db.commit()
    b.db.close()
    monkeypatch.setattr(models,"complete",Mock(side_effect=["","ok"]))
    b=Board(tmp_path/"db",1,None)
    b.pool.shutdown()
    assert b.get(t)["answer"]=="ok" and b.get(t)["attempts"]==2

@pytest.mark.parametrize("name,key,data",[
 ("gemini","GEMINI_API_KEY",{"candidates":[{"content":{"parts":[{"text":"ok"}]}}]}),
 ("grok","XAI_API_KEY",{"choices":[{"message":{"content":"ok"}}]}),
 ("claude","ANTHROPIC_API_KEY",{"content":[{"text":"ok"}]})])
def test_provider(name,key,data,monkeypatch):
    monkeypatch.setenv(key,"placeholder")
    post=Mock()
    post.return_value.raise_for_status.return_value.json.return_value=data
    monkeypatch.setattr(models.httpx,"post",post)
    assert models.complete("hello",dict(models.settings(),provider=name))=="ok"

def test_auth(monkeypatch):
    monkeypatch.setenv("HUB_TOKEN","secret")
    with pytest.raises(main.HTTPException):
        main.auth("Bearer invalid")
    main.auth("Bearer secret")

