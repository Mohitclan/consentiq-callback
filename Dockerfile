# ConsentIQ voice agent (WP1) for Cloud Run: call screen + /ws/call bridge + A2A server on $PORT.
FROM python:3.12-slim
WORKDIR /srv
COPY app/planner/requirements.txt app/planner/requirements.txt
RUN pip install --no-cache-dir -r app/planner/requirements.txt numpy websockets
COPY app app
COPY eval eval
ENV VOICE_HOST=0.0.0.0 PYTHONUNBUFFERED=1 CONSENTIQ_DB=/tmp/cases.db CONSENTIQ_OUT=/tmp/var
CMD ["python", "-m", "app.voice.server"]
