"""WP1 – ConsentIQ Callback Voice Agent (ADK run_live + Gemini Live native audio).

    settings.py    auth (Gemini API key or Vertex AI on the credited project), model names
    agent.py       ADK agent: Hinglish call script, senior pacing, soft identity, teach-back, tools
    backend.py     AdkLiveBackend – plugs into the /ws/call bridge (app/ui) as backend "adk_live"
    post_call.py   post-call Gemini Flash pass over the transcript + "both agree" check (rules stay in code)
    campaigns.py   campaign call queue shared by the A2A executor and the bridge
    server.py      one process: call screen + /ws/call bridge + real A2A voice agent for the planner
"""
