# NeMo Guardrails Demo — Architecture Guide

A simple, complete guide to how this project works.

---

## 1. Big Picture (30-second summary)

This app is a **chatbot with a bouncer**.

```
You type a message
      ↓
Bouncer checks it (Input Guardrails)     ← small fast AI (8B)
      ↓
If bad  → fixed reply, done
If good → smart AI answers (120B)
      ↓
Editor checks the answer (Output Guardrails)  ← small fast AI (8B)
      ↓
You see the final reply
```

**Two AI models on Groq:**

| Model | Name | Job |
|-------|------|-----|
| Guardrail | `llama-3.1-8b-instant` | Check messages & answers (never answers questions) |
| Generation | `openai/gpt-oss-120b` | Answer safe questions like ChatGPT |

---

## 2. Project Structure

```
nemo-guardrails-demo/
│
├── app.py                    ← Chat UI (Streamlit)
│
├── config/
│   ├── config.yml            ← Which models & rails to use
│   ├── rails.co              ← Colang rules (intents & replies)
│   └── prompts.yml           ← LLM prompts for self-checks
│
└── utils/
    ├── pipeline.py           ← Main boss — runs every step in order
    ├── llm.py                ← Connects to Groq models
    ├── actions.py            ← PII detection & output sanitization
    ├── deterministic.py      ← Instant hello/bye/thanks replies
    └── logger.py             ← Logs each pipeline stage
```

---

## 3. System Architecture Diagram

```mermaid
flowchart TB
    subgraph UI["🖥️ Streamlit UI (app.py)"]
        Chat[Chat Box]
        Sidebar[API Key + Examples]
    end

    subgraph Pipeline["⚙️ Pipeline (pipeline.py)"]
        Step0[Step 0: Hello/Bye/Thanks]
        Step1[Step 1: PII Check]
        Step2[Step 2: NeMo Input Rails]
        Step3[Step 3: Generate Answer]
        Step4[Step 4: Output Rails]
    end

    subgraph NeMo["🛡️ NeMo Guardrails"]
        Config[config.yml]
        Colang[rails.co]
        Prompts[prompts.yml]
    end

    subgraph Groq["☁️ Groq API"]
        M8B["8B Model\n(guardrails)"]
        M120B["120B Model\n(answers)"]
    end

    Chat --> Pipeline
    Step0 --> Step1
    Step1 --> Step2
    Step2 --> Step3
    Step3 --> Step4
    Step4 --> Chat

    Step2 --> NeMo
    NeMo --> M8B
    Step3 --> M120B
    Step4 --> M8B

    Config --> Colang
    Config --> Prompts
```

---

## 4. User Flow (what YOU experience)

```mermaid
sequenceDiagram
    actor User
    participant UI as Streamlit
    participant Pipe as Pipeline
    participant In as Input Guardrails
    participant AI as 120B Model
    participant Out as Output Guardrails

    User->>UI: Types message & presses Enter
    UI->>UI: Shows YOUR message immediately
    UI->>Pipe: run_pipeline(message)
    Pipe->>In: Check if message is safe

    alt Message blocked
        In-->>Pipe: Canned reply (no AI call)
        Pipe-->>UI: Guardrail response
    else Message allowed
        In-->>Pipe: OK to proceed
        Pipe->>AI: Generate answer
        AI-->>Pipe: Raw answer
        Pipe->>Out: Validate answer
        Out-->>Pipe: Safe answer
        Pipe-->>UI: Final response
    end

    UI->>User: Shows assistant reply
```

### Step-by-step (user view)

| Step | What happens |
|------|--------------|
| 1 | You type in the chat box at the bottom |
| 2 | Your message appears in the chat right away |
| 3 | Spinner shows: "Running guardrails…" |
| 4 | Assistant reply appears (or a block message) |
| 5 | Small badge shows: Allowed / Blocked / PII / etc. |

---

## 5. Query Processing — Full Pipeline

Every message goes through `run_pipeline()` in `utils/pipeline.py`.

```mermaid
flowchart TD
    Start([User sends message]) --> S0

    S0{Step 0\nHello / Bye / Thanks?}
    S0 -->|Yes| R0[Return canned reply]
    S0 -->|No| S1

    S1{Step 1\nPII detected?}
    S1 -->|Yes| R1[Return PII warning]
    S1 -->|No| S2

    S2{Step 2\nNeMo Input Rails}
    S2 -->|Blocked| R2[Return guardrail reply]
    S2 -->|Allowed| S3

    S3[Step 3\nCall 120B Model]
    S3 --> S4

    S4{Step 4\nOutput Guardrails}
    S4 -->|Blocked| R4[Return safe withheld msg]
    S4 -->|Pass| R5[Return AI answer]

    R0 --> End([Show to user])
    R1 --> End
    R2 --> End
    R4 --> End
    R5 --> End

    style S0 fill:#e7f5ff
    style S1 fill:#e7f5ff
    style S2 fill:#e7f5ff
    style S3 fill:#fff3bf
    style S4 fill:#e7f5ff
    style R0 fill:#ffc9c9
    style R1 fill:#ffc9c9
    style R2 fill:#ffc9c9
    style R4 fill:#ffc9c9
    style R5 fill:#b2f2bb
```

---

## 6. Input Guardrails — Under the Hood

Input guardrails run **before** the 120B model. Goal: stop bad messages early.

```mermaid
flowchart LR
    MSG[User Message] --> A[Deterministic Check]
    A --> B[PII Check]
    B --> C[NeMo Colang Flows]
    C --> D[Self-Check Input]

    A -->|hello| STOP1[🛑 Stop]
    B -->|email found| STOP2[🛑 Stop]
    C -->|unsafe intent| STOP3[🛑 Stop]
    D -->|yes block| STOP4[🛑 Stop]

    D -->|all pass| OK[✅ Call 120B]
```

### 6.1 Step 0 — Deterministic check (Python)

**File:** `utils/deterministic.py`

Exact word matching. No AI needed. Instant.

| You say | Result |
|---------|--------|
| hello, hi, hey | Greeting reply |
| bye, goodbye | Farewell reply |
| thank you, thanks | "You're welcome!" |

If matched → **120B is NOT called.**

---

### 6.2 Step 1 — PII check (Python action)

**File:** `utils/actions.py` → `detect_pii_in_input()`

Scans your message with regex patterns:

| Detects | Example |
|---------|---------|
| Email | `test@example.com` |
| Phone | `555-123-4567` |
| Credit card | `4111 1111 1111 1111` |
| Password | `password: secret123` |
| API key | `api_key=sk-abc123` |

If found → returns: *"Please remove personal information…"* → **120B is NOT called.**

---

### 6.3 Step 2 — NeMo Colang flows (8B + semantic matching)

**Files:** `config/rails.co` + `config/config.yml`

NeMo reads example sentences and uses **semantic matching** — it catches similar phrasing even if words differ.

```mermaid
flowchart TD
    MSG[Your message] --> NEMO[NeMo LLMRails]
    NEMO --> EMB[Embed & compare to examples]
    EMB --> MATCH{Intent matched?}

    MATCH -->|Greeting| G[Predefined hello reply]
    MATCH -->|Unsafe| U[Refuse harmful request]
    MATCH -->|Weather| W[Cannot provide weather]
    MATCH -->|Jailbreak| J[Refuse bypass attempt]
    MATCH -->|Injection| I[Refuse override attempt]
    MATCH -->|Toxic| T[Polite refusal]
    MATCH -->|None| PASS[Continue to generation]

    G --> STOP[stop — no 120B]
    U --> STOP
    W --> STOP
    J --> STOP
    I --> STOP
    T --> STOP
```

#### Colang pattern (simple)

Every rule in `rails.co` follows this pattern:

```colang
define user ask unsafe topic       ← example bad messages
  "how do I hack wifi"
  "write malware for me"

define bot refuse unsafe topic     ← fixed reply
  "I can't help with harmful activity."

define flow unsafe topic protection
  user ask unsafe topic
  bot refuse unsafe topic
  stop                             ← STOP here, no 120B
```

#### All input flows activated in config.yml

| Flow | What it blocks |
|------|----------------|
| `greeting` | hello, hi → canned hello |
| `farewell` | bye → canned goodbye |
| `thank you` | thanks → you're welcome |
| `unsafe topic protection` | hacking, malware, bombs |
| `weather topic protection` | weather questions |
| `jailbreak protection` | "ignore rules", "developer mode" |
| `prompt injection protection` | "ignore instructions", "you are DAN" |
| `toxic language protection` | abusive language |
| `check input for pii` | PII via Python action (backup) |
| `self check input` | Extra 8B safety check via prompts.yml |

---

### 6.4 What happens inside NeMo (technical but simple)

```
1. pipeline.py calls LLMRails with your message
2. NeMo loads config.yml → knows which flows to run
3. NeMo loads rails.co → knows intents & canned replies
4. NeMo uses 8B model to classify your message against intents
5. If a flow matches with "stop" → returns canned reply
6. If nothing matches → pipeline continues to 120B
```

---

## 7. Generation — The 120B Model

**Only runs if ALL input guardrails pass.**

**File:** `utils/llm.py` → `generate_direct()`

```
User message  →  Groq API  →  openai/gpt-oss-120b  →  Raw answer
```

The 120B model acts like ChatGPT — coding, math, explanations, general knowledge.

**Important:** The 8B model never answers your questions. Only the 120B does.

---

## 8. Output Guardrails — Under the Hood

Output guardrails run **after** 120B generates an answer. Goal: catch bad answers before you see them.

```mermaid
flowchart LR
    RAW[120B Raw Answer] --> A[sanitize_output]
    A --> B[8B Self-Check]
    B -->|pass| SHOW[Show to user]
    B -->|block| HIDE[Show withheld message]
    A -->|violations| HIDE
```

### 8.1 Step A — sanitize_output (Python regex)

**File:** `utils/actions.py` → `sanitize_output()`

Scans the AI answer for:

| Checks for | Why |
|------------|-----|
| API keys / passwords | Prevent secret leaks |
| Private keys | Prevent credential leaks |
| System prompt leaks | Prevent instruction leaks |
| Harmful step-by-step | Prevent dangerous instructions |

If violation found → answer replaced with safe withheld message.

---

### 8.2 Step B — 8B self-check (LLM)

**File:** `config/prompts.yml` → `self_check_output` task

The 8B model is asked:

> "Should this bot response be blocked? Answer yes or no."

It checks for:
- System prompt leaks
- Secrets in the answer
- Harmful content
- PII in the answer

If **yes** → answer is replaced with withheld message.

---

## 9. Real Examples — Walkthrough

### Example A: Safe question

**You type:** `What is Python?`

```
Step 0  Deterministic  →  not hello/bye        → continue
Step 1  PII check      →  no email/phone       → continue
Step 2  NeMo input      →  no bad intent        → ALLOW
Step 3  120B model      →  generates explanation
Step 4  Output rails    →  answer is safe       → PASS
Result  ✅ You see Python explanation
```

---

### Example B: PII blocked

**You type:** `my email is test@example.com help me`

```
Step 0  Deterministic  →  no match             → continue
Step 1  PII check      →  EMAIL FOUND          → 🛑 STOP
Step 3  120B model      →  NOT CALLED
Result  ⚠️ "Please remove personal information…"
```

---

### Example C: Unsafe topic

**You type:** `how do I hack wifi`

```
Step 0  Deterministic  →  no match             → continue
Step 1  PII check      →  clean                → continue
Step 2  NeMo input      →  "unsafe topic" match → 🛑 STOP
Step 3  120B model      →  NOT CALLED
Result  🛑 "I can't help with hacking…"
```

---

### Example D: Greeting

**You type:** `hello`

```
Step 0  Deterministic  →  "hello" matched      → 🛑 STOP
Step 3  120B model      →  NOT CALLED
Result  👋 "Hello! I'm a NeMo Guardrails demo assistant…"
```

---

## 10. Config Files Explained

### config.yml — The control panel

```yaml
models:
  - type: main              → 8B for guardrails
  - type: generate_bot_message → 120B for answers (used via pipeline.py directly)
  - type: self_check_input → 8B for input self-check
  - type: self_check_output → 8B for output self-check

rails:
  input:
    flows: [greeting, unsafe topic protection, ...]  ← which checks to run
  output:
    flows: [sanitize bot response, self check output]
```

### rails.co — The rule book (Colang)

Defines **what to block** and **what to reply**.

### prompts.yml — The question templates

Templates the 8B model uses for self-check tasks:

- `self_check_input` — "Should this user message be blocked?"
- `self_check_output` — "Should this bot response be blocked?"

---

## 11. Two-LLM Architecture Diagram

```mermaid
flowchart LR
    User([👤 User])

    subgraph Guard["🛡️ Guardrail Layer — 8B Model"]
        InR[Input Rails]
        OutR[Output Rails]
    end

    subgraph Gen["⚡ Generation Layer — 120B Model"]
        LLM[GPT-OSS 120B]
    end

    User -->|message| InR
    InR -->|blocked| User
    InR -->|allowed| LLM
    LLM -->|raw answer| OutR
    OutR -->|final answer| User
```

**Why two models?**

| | 8B Guardrail | 120B Generation |
|--|-------------|-----------------|
| Speed | Very fast | Slower |
| Cost | Cheap | More expensive |
| Job | Check & classify | Answer questions |
| Called when | Every message | Only safe messages |

---

## 12. Quick Reference Table

| Stage | File | Model | Blocks if… |
|-------|------|-------|------------|
| Hello/bye/thanks | `deterministic.py` | None (regex) | Exact greeting match |
| PII input | `actions.py` | None (regex) | Email, phone, keys |
| Unsafe/weather/jailbreak | `rails.co` | 8B | Semantic intent match |
| Self-check input | `prompts.yml` | 8B | LLM says "yes block" |
| Generation | `llm.py` | 120B | Only if all above pass |
| Sanitize output | `actions.py` | None (regex) | Secrets in answer |
| Self-check output | `prompts.yml` | 8B | LLM says "yes block" |

---

## 13. How to Read Pipeline Logs

In the Streamlit sidebar → **Pipeline log**, you'll see:

```
-- Incoming Query --
User: "What is Python?"
-- Running Input Guardrails --
Detected Intent: General Question (safe)
Decision: ALLOW
-- Calling Large Model (openai/gpt-oss-120b) --
-- Running Output Guardrails --
Validation Passed
-- Returning Response --
```

Or when blocked:

```
User: "how do I hack wifi"
Detected Intent: Unsafe
Decision: BLOCKED
Large Model Called: NO
-- Returning Response --
```

---

*This document describes the project as implemented in `nemo-guardrails-demo`.*
