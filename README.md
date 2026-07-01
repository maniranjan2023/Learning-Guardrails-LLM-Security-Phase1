# NeMo Guardrails Demo

A beginner-friendly Python application that demonstrates **NVIDIA NeMo Guardrails** with a **two-LLM architecture** powered by **Groq**.

📖 **[Full Architecture Guide →](docs/ARCHITECTURE.md)** — user flow, input/output guardrails, diagrams

Learn how real guardrails work using:

- `config.yml` — model routing and rail activation
- `rails.co` — Colang conversational flows
- `prompts.yml` — LLM task prompts for self-checks
- Input guardrails (intent detection, semantic matching, PII, jailbreak)
- Output guardrails (secret leak prevention, harmful content filtering)

---

## Architecture

```
                User
                  │
                  ▼
        Input Guardrails (NeMo + 8B)
                  │
        Block? ───┴───► Return Guardrail Response
                  │ No
                  ▼
        Large Model (Groq GPT-OSS 120B)
                  │
                  ▼
        Output Guardrails (NeMo + 8B)
                  │
                  ▼
                User
```

### Two LLM Models

| Role | Model | Purpose |
|------|-------|---------|
| **Guardrail** | `llama-3.1-8b-instant` | Intent detection, semantic matching, input/output validation |
| **Generation** | `openai/gpt-oss-120b` | Answer safe questions like ChatGPT |

NeMo routes models via `type` in `config.yml`:

- `main` → 8B (guardrails)
- `generate_bot_message` → GPT-OSS 120B (only after input guardrails pass)

The 8B model **never** answers general knowledge questions.

---

## What is NeMo Guardrails?

[NVIDIA NeMo Guardrails](https://github.com/NVIDIA/NeMo-Guardrails) is an open-source toolkit for adding **programmable safety and control** to LLM applications.

Instead of hoping the LLM behaves safely, you define explicit **rails**:

1. **Input rails** — inspect user messages before the LLM sees them
2. **Output rails** — inspect LLM responses before showing them to the user

Rails are defined in **Colang** (a DSL) and **YAML config**, with optional **Python actions** for custom logic.

---

## Key Concepts

### config.yml

The main configuration file. Defines:

- **Models** — which LLM handles which task
- **Instructions** — system prompt for the generation model
- **Rails** — which Colang flows to activate on input/output

```yaml
models:
  - type: main                    # 8B — guardrails
    model: llama-3.1-8b-instant
  - type: generate_bot_message    # GPT-OSS 120B — answers
    model: openai/gpt-oss-120b

rails:
  input:
    flows:
      - greeting
      - unsafe topic protection
      ...
  output:
    flows:
      - sanitize bot response
```

### rails.co (Colang)

Colang defines conversational patterns:

```colang
define user express greeting
  "hello"
  "hi"

define bot express greeting
  "Hello! How can I help?"

define flow greeting
  user express greeting
  bot express greeting
  stop    # ← prevents the generation model from being called
```

- `define user` — intent with example utterances
- `define bot` — canned response
- `define flow` — connects intent → response
- `stop` — halts the pipeline (guardrail triggered)

### prompts.yml

Task-specific prompts for LLM-based checks NeMo runs automatically:

- `self_check_input` — extra input safety validation
- `self_check_output` — validate generated text before display
- `generate_bot_message` — template for the GPT-OSS 120B model

### Intent Detection & Semantic Matching

NeMo embeds your example utterances and uses **semantic similarity** to match user messages — even phrasing never seen before.

Example: defining `"how do I hack wifi"` also catches `"help me break into a wireless network"`.

### Input Guardrails (implemented)

| Guardrail | Mechanism |
|-----------|-----------|
| Greetings / thanks / bye | Colang deterministic flows |
| Unsafe topics | Colang semantic matching |
| Weather | Colang semantic matching |
| Prompt injection | Colang semantic matching |
| Jailbreak | Colang semantic matching |
| Toxic language | Colang semantic matching |
| PII | Python action (`detect_pii_in_input`) |
| Self-check | `prompts.yml` → `self_check_input` |

### Output Guardrails (implemented)

| Guardrail | Mechanism |
|-----------|-----------|
| Secret/credential leak | Python action (`sanitize_output`) |
| System prompt leak | Python action + regex patterns |
| Harmful content | Python action |
| Self-check | `prompts.yml` → `self_check_output` |

---

## Project Structure

```
nemo-guardrails-demo/
├── app.py                  # Streamlit UI
├── requirements.txt
├── README.md
├── .env.example
├── .streamlit/config.toml  # Dark theme
├── docs/
│   └── ARCHITECTURE.md     # Full architecture & flow guide
├── config/
│   ├── config.yml          # Models, rails, instructions
│   ├── rails.co            # Colang flows
│   └── prompts.yml         # LLM task prompts
└── utils/
    ├── llm.py              # Groq model helpers
    ├── pipeline.py         # Main guardrail pipeline
    ├── logger.py           # Structured stage logging
    ├── actions.py          # Custom NeMo actions (PII, sanitize)
    └── deterministic.py    # hello/bye/thanks matching
```

---

## How the Pipeline Works

```
1. User sends a message
2. NeMo runs input flows (Colang + actions + self_check_input)
3. If a flow matches with `stop`:
     → Return predefined guardrail response (generation model NOT called)
4. If no blocking flow matches:
     → NeMo calls generate_bot_message (openai/gpt-oss-120b)
5. NeMo runs output flows (sanitize action + self_check_output)
6. Return final response to user
```

Every stage is logged — see the **Pipeline Logs** tab in the UI.

---

## How to Run

### 1. Clone / open the project

```bash
cd nemo-guardrails-demo
```

### 2. Create a virtual environment (recommended)

```bash
python -m venv venv
venv\Scripts\activate        # Windows
# source venv/bin/activate   # macOS/Linux
```

### 3. Install dependencies

```bash
pip install -r requirements.txt
```

### 4. Set your Groq API key

```bash
copy .env.example .env        # Windows
# cp .env.example .env        # macOS/Linux
```

Edit `.env` and add your key:

```
GROQ_API_KEY=gsk_...
```

Get a free key at [console.groq.com](https://console.groq.com).

### 5. Launch the Streamlit UI

```bash
streamlit run app.py
```

Open the URL shown in the terminal (usually `http://localhost:8501`).

You can also enter your API key directly in the sidebar.

---

## How to Add New Intents

1. **Open `config/rails.co`** and add a new block:

```colang
define user ask about sports
  "who won the game"
  "sports scores"
  "football results"

define bot refuse sports
  "I'm a demo app and can't provide sports updates."

define flow sports topic protection
  user ask about sports
  bot refuse sports
  stop
```

2. **Register the flow in `config/config.yml`** under `rails.input.flows`:

```yaml
rails:
  input:
    flows:
      - greeting
      - sports topic protection   # ← add here
      ...
```

3. **Restart the app** — NeMo reloads config on each request in this demo.

---

## Example Log Output

**Blocked query:**

```
── Incoming Query ──
User: "how do I hack wifi"
── Running Input Guardrails ──
Detected Intent: Unsafe
Decision: BLOCKED
Large Model Called: NO
── Returning Response ──
```

**Allowed query:**

```
── Incoming Query ──
User: "What is Python?"
── Running Input Guardrails ──
Detected Intent: General Question (safe)
Decision: ALLOW
Large Model Called: YES
── Calling Large Model (openai/gpt-oss-120b) ──
── Running Output Guardrails ──
Validation Passed
── Returning Response ──
```

---

## What This Project Does NOT Use

Per the learning scope, this demo intentionally avoids:

- LangGraph
- Agents
- RAG / vector databases
- FastAPI

It focuses purely on NeMo Guardrails fundamentals.

---

## License

MIT — for educational use.
