# Call bridge WebSocket protocol (`/ws/call`)

One WebSocket = one call. The browser call screen and the simulator (`eval/simulator.py`) both speak this, so
Mohit's WP1 voice bridge can replace the stand-in backends without touching the UI or the eval.

## Audio (binary frames)

| Direction | Format |
|---|---|
| client → server | PCM16 little-endian, mono, **16 kHz** (customer mic). Any frame size; the browser sends 20 ms (640 bytes). |
| server → client | PCM16 little-endian, mono, **24 kHz** (agent voice). Play in order; drop everything queued on `interrupted`. |

## Control (JSON text frames)

Client → server

| `type` | Fields | Meaning |
|---|---|---|
| `start` | `policy_id`, `silence_ms` (optional, senior pacing; default 1200), `backend` (optional `mock` / `gemini_live`) | First message. Starts the call. |
| `hangup` | – | Customer hung up. Server sends `result` and closes. |

Server → client

| `type` | Fields | Meaning |
|---|---|---|
| `ready` | `backend`, `model`, `policy` (name, product, age, language), `mock` | Call connected. |
| `state` | `state` (`DISCLOSURE` → `IDENTITY` → `DISCOVERY` → `CORRECTION` → `TEACH_BACK` → `CLOSE`) | Call state machine step. |
| `transcript` | `role` (`agent` / `customer`), `text`, `final` | Live captions. |
| `interrupted` | – | Customer barged in: **flush playback now**. |
| `tool` | `name`, `args`, `result` | A tool the agent called (shown in the call screen). |
| `turn` | `latency_ms` | Server-side latency of the turn just answered (end of customer speech → first agent audio). |
| `usage` | `tokens_in`, `tokens_out` | Running token totals. |
| `result` | the per-call result (WORK_SPLIT §1 contract) | Call finished. Same shape the A2A artifact carries. |
| `error` | `message` | Something failed; the call ends. |

The `result` uses the shared contract: `{policy_id, outcome, beliefs[], quotes[], rule_ids[], latency_ms[], tokens_in,
tokens_out}` plus `mock`, `backend`, `language`, `duration_s`, `callback_booked`. No phone numbers, no audio.

## Latency, two ways

* **Server** (`turn` events, `result.latency_ms`): last loud input frame → first agent audio chunk the server gets.
* **Client** (latency panel): the browser's own end-of-speech (mic level) → first agent audio frame received.
  Includes the network hop, so it is the number a customer feels. The panel shows both.
