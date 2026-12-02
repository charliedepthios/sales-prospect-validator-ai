# 3-Layer AI Sales Prospect Validator & Omnichannel Lead Router

[![Python 3](https://img.shields.io/badge/Python-3.10%2B%20(Zero%20Deps)-3776AB?logo=python&logoColor=white)](./validator_app/server.py)
[![n8n Workflow](https://img.shields.io/badge/n8n-7--Node%20Webhook%20Router-EA4B71?logo=n8n&logoColor=white)](./n8n/social_lead_router_workflow.json)
[![Privacy by Design](https://img.shields.io/badge/Privacy-PII%20Masking%20%2B%20SHA--256%20Dedup-059669)](#privacy--compliance-engineering)
[![License: MIT](https://img.shields.io/badge/License-MIT-0f172a.svg)](./LICENSE)

> **Live Interactive Case Study:** [https://charliedepthios.github.io/sales-prospect-validator-ai/](https://charliedepthios.github.io/sales-prospect-validator-ai/) *(served via GitHub Pages from `/docs`)*

A **privacy-first, hybrid deterministic + multi-agent AI automation system** engineered to eliminate fake CRM prospect entries, segment budget-constrained leads, and automate 24/7 social media lead qualification & branch routing.

Built as a production-ready pilot architecture and functional prototype for an anonymized **29-branch automotive dealership group (235 sales reps)** in Bali, Indonesia.

---

## 1. Business Problem & Data Discovery

Sales reps were required to log **5 new WhatsApp prospects per day**, causing widespread quota gaming. Auditing **84,902 historical CRM records** (4 months) and **46 public branch social media accounts** uncovered the root causes:

| Diagnostic Metric | Verified Finding | Operational Impact |
| :--- | :--- | :--- |
| **Invalid / Placeholder Phone Numbers** | **14.9%** (`12,621` records; 1 dummy number reused across `1,019` names) | Daily quotas looked full while real buyer pipelines stayed empty |
| **Exact-5 Daily Quota Pattern** | **37.1%** of rep workdays had exactly 5 entries | Input volume tracked daily quota pressure, not genuine buyer meetings |
| **Single Follow-Up Drop-Off** | **88.8%** (`75,367` records) stopped at 1 follow-up | Lack of structured follow-up discipline & lead prioritization |
| **Unsegmented "Interested / Budget-Constrained" Cohort** | **29,012** prospects | High-potential buyers lacked financing barrier tagging (Down Payment vs. Installment vs. Timing) |
| **Channel Conversion Gap** | **19.8%** Social (**25.5%** TikTok) vs. **2.2%** Cold Canvassing | **9x–11x** higher conversion on social channels, yet 12+ branch bios had no WhatsApp CTA & 4 TikTok accounts were locked |

---

## 2. System Architecture (Hybrid Deterministic + Multi-Agent AI)

LLMs are prone to arithmetic slips on dense tables and should not spend tokens counting duplicates. This architecture splits **exact rules + PII protection** into deterministic Python code and delegates **semantic reasoning + classification** to three focused AI agents.

```mermaid
flowchart LR
    subgraph L1["Layer 01 · Deterministic Audit (Python 3)"]
        A["CRM Export CSV/TSV"] --> B["Placeholder & Duplicate Check\n+ Cross-Day SHA-256 Hash\n+ Auto PII Masking"]
    end

    subgraph L2["Layer 02 & 03 · Multi-Agent LLM (REST API / MCP)"]
        B --> C["Agent 1: Prospect Validator\nRisk Score vs Buyer Score\n+ Financing Barrier Tagging"]
        C --> D["Agent 2: Hierarchy Monitor\nSales · Supervisor · Branch · Owner\n(RAG Grounded, Zero PII)"]
    end

    subgraph INB["Inbound Social Pipeline (n8n + AI)"]
        E["IG / TikTok / WA Webhook"] --> F["n8n Node 2\nNormalize & Mask PII"]
        F --> G["Agent 3: Social Qualifier\nIntent Filter (1.5-4.1s)\nAnti-Spam + Branch Routing"]
        G --> H{"Buyer Intent?"}
        H -- "Yes (HOT/WARM)" --> I["Route to Nearest Branch\n15-min Sales SLA Alert"]
        H -- "No (Casual/Spam)" --> J["Ignore / No DM Spam\nProtect Verified Account"]
    end
```

---

## 3. Repository Structure

```text
sales-prospect-validator-ai/
├── README.md                              # Project documentation & architecture overview
├── docs/
│   └── index.html                         # Interactive portfolio case study (GitHub Pages ready)
├── validator_app/
│   ├── server.py                          # Zero-dependency Python 3 audit engine + secure LLM proxy
│   └── public/
│       ├── index.html                     # 3-Layer Prospect Validator web UI
│       ├── style.css                      # Clean responsive UI stylesheet
│       └── app.js                         # Interactive filtering, CSV export & AI triggers
├── n8n/
│   ├── social_lead_router_workflow.json   # Importable 7-node n8n webhook routing workflow
│   └── test_webhook.ps1                   # PowerShell simulation harness (3 test payloads)
├── sample_data/
│   └── sample_crm_export.csv              # Anonymized 15-row CRM test dataset
├── .env.example                           # Environment variable template (no real secrets)
├── .gitignore                             # Excludes .env, local hash history, and cache files
└── LICENSE                                # MIT License
```

---

## 4. Privacy & Compliance Engineering

- **Zero Customer Contact:** Replaced intrusive customer QR-scan and auto-blast WhatsApp concepts with internal risk-based supervisor sampling — preventing customer friction, CRM double-entry, and platform bans.
- **PII Masking & Hash-Only History (UU PDP Ready):** Valid customer phone numbers are automatically masked (`0819-****-4412`) before rendering or sending to any LLM. Cross-day duplicate detection persists only one-way **SHA-256 hashes** (`HASH_XXXXXX`) — verified **0 raw phone numbers** stored on disk.
- **Private-Tier LLM Selection:** All three AI agents run on `DATA_PRIVACY_PRIVATE` models (`$0.00` pilot inference cost) so prompts are never logged or used for provider training.
- **Platform ToS Guardrails:** Social automation strictly targets user-initiated comments, DMs, and Click-to-WhatsApp funnels (explicitly rejecting unofficial *"Like"* scrapers/bots). For Phase 2 live sales chat monitoring, architectural analysis recommends Meta's official **WhatsApp Business API Coexistence** (`messages` + `smb_message_echoes` webhooks on dedicated work numbers) over unofficial WhatsApp Web libraries.

---

## 5. Quick Start (Run Locally in 60 Seconds)

### A. Run the 3-Layer Prospect Validator Web App (Python 3 — Zero `pip install`)
```bash
# 1. Clone the repository
git clone https://github.com/charliedepthios/sales-prospect-validator-ai.git
cd sales-prospect-validator-ai

# 2. (Optional) Configure your LLM API key for Layer 02 & 03 AI calls
cp .env.example .env
# Edit .env and add your LLM_API_KEY (Layer 01 works 100% offline without an API key)

# 3. Start the local server
python validator_app/server.py
```
Open **`http://127.0.0.1:8765`**, click **"Load Sample CRM Data (15 Rows)"**, and test deterministic validation, cross-day hash deduplication, CSV export, and optional AI layers.

### B. Import & Test the 7-Node n8n Social Lead Router
1. Open n8n (`http://localhost:5678`) → **Menu (`⋮`) → Import from File** → select [`n8n/social_lead_router_workflow.json`](./n8n/social_lead_router_workflow.json).
2. Configure your `X-API-KEY` header inside Node 3 (`AI Social Qualifier`).
3. Activate the workflow (or click **Test workflow**) and run [`n8n/test_webhook.ps1`](./n8n/test_webhook.ps1) to simulate:
   - An Instagram buyer comment (auto-classified `BUYER_INTENT`, routed to nearest branch, DM enabled)
   - A casual TikTok entertainment comment (`ENGAGEMENT_ONLY`, anti-spam block, zero DM sent)
   - An inbound WhatsApp lead with a down-payment constraint (`HOT`, `DOWN_PAYMENT_CONSTRAINT`, 15-min sales SLA alert)

---

## 6. Verified Prototype Metrics

- **Deterministic Engine Tests:** Automated verification passed for placeholder detection, intra-day & cross-day SHA-256 duplicate detection, ethical `HONEST_NO_PHONE` recognition, barrier classification, and **zero raw PII leakage**.
- **AI Guardrail Evaluation:** **92.5%** automated evaluation score on zero-customer-contact & policy refusal scenarios.
- **Inbound Routing Speed:** **1.50s** latency on anti-spam comment filtering and **4.08s** on full WhatsApp lead qualification + branch routing at **$0.00** pilot credit cost.

---

## Author

**Charlie** — AI Automation & n8n Workflow Specialist (Remote / Async · Bali, UTC+8)  
Background in Visual Communication Design, Marketing, and Business Operations.
