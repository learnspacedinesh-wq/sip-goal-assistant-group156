"""Web chat UI + JSON API for the SIP Goal Planning Assistant (Member 4).

    python app.py                       -> http://127.0.0.1:5000
    POST /api/chat   {"session_id": "...", "message": "..."}  -> reply, intent, entities, state
    GET  /api/state/<session_id>                               -> current dialogue state
    POST /api/reset  {"session_id": "..."}                     -> clears the dialogue state
    GET  /api/health                                           -> liveness check
"""
from __future__ import annotations

import os

from flask import Flask, jsonify, render_template, request

from sip_assistant import SIPAssistant
from sip_assistant.response import templates as T

app = Flask(__name__)
_sessions: dict[str, SIPAssistant] = {}


def _get_bot(session_id: str | None) -> SIPAssistant:
    if session_id and session_id in _sessions:
        return _sessions[session_id]
    bot = SIPAssistant(session_id=session_id)
    _sessions[bot.session_id] = bot
    return bot


@app.get("/")
def index():
    return render_template("index.html", greeting=T.GREETING)


@app.get("/api/health")
def health():
    return jsonify(status="ok")


@app.post("/api/chat")
def chat():
    body = request.get_json(silent=True) or {}
    message = str(body.get("message", "")).strip()
    if not message:
        return jsonify(error="message is required"), 400
    if len(message) > 1000:
        return jsonify(error="message too long (max 1000 characters)"), 400
    bot = _get_bot(body.get("session_id"))
    reply = bot.respond(message)
    state = {k: v for k, v in reply.state.items() if k != "history"}
    return jsonify(session_id=bot.session_id, reply=reply.text, intent=reply.intent,
                   confidence=round(reply.confidence, 3), entities=reply.entities,
                   action=reply.action, latency_ms=round(reply.latency_ms, 2), state=state)


@app.get("/api/state/<session_id>")
def get_state(session_id: str):
    bot = _get_bot(session_id)
    return jsonify(bot.state.to_dict())


@app.post("/api/reset")
def reset():
    body = request.get_json(silent=True) or {}
    bot = _get_bot(body.get("session_id"))
    bot.reset()
    return jsonify(session_id=bot.session_id, status="reset")


if __name__ == "__main__":
    port = int(os.getenv("PORT", "5000"))
    app.run(host=os.getenv("HOST", "127.0.0.1"), port=port, debug=False)
