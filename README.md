# PulseGuard — Serverless Uptime & Incident Response Monitor

PulseGuard is a lightweight, 100% Free-Tier serverless uptime and incident response dashboard built on Amazon Web Services (AWS) for **AWS Winter League 2026**. It automatically checks website/API endpoints on a schedule, tracks response latency, stores monitor state in Amazon DynamoDB, publishes custom metrics to Amazon CloudWatch, and triggers optional email alerts via Amazon SNS.

## Features
- **Automated Health Checks:** Scheduled HTTP/HTTPS endpoint monitoring every 5 minutes via Amazon EventBridge.
- **Real-Time Status Dashboard:** Single-page web interface (`index.html`) showing uptime status, latency, and incident history.
- **Custom Metrics & Alerting:** Latency metrics pushed to Amazon CloudWatch (`PulseGuard` namespace) with optional Amazon SNS email notifications for downtime events.
- **Cost-Safe Free-Tier Design:** Uses DynamoDB `PROVISIONED` capacity (`5 RCU / 5 WCU`), well within the Always Free `25 RCU / 25 WCU` allowance.

## Tech Stack & AWS Services
- **Frontend:** HTML, CSS, JavaScript (`index.html`), ready for **AWS Amplify** (`amplify.yml`) or static hosting.
- **Backend / Compute:** **AWS Lambda** (`PulseGuardAPI`, Python 3.12) exposed via a Lambda Function URL.
- **Database:** **Amazon DynamoDB** (`PulseGuardMonitors`, Provisioned 5 RCU / 5 WCU).
- **Scheduling:** **Amazon EventBridge** (`PulseGuardEvery5Mins`, `rate(5 minutes)`).
- **Observability & Alerts:** **Amazon CloudWatch** (custom latency metrics) and **Amazon SNS** (email alerts).

## Repository Structure
```text
PulseGuard/
├── index.html          # Frontend dashboard
├── lambda_function.py  # AWS Lambda backend handler (Python 3.12)
├── amplify.yml         # AWS Amplify build configuration
├── ARCHITECTURE.md     # Detailed serverless architecture & free-tier design
├── .gitignore          # Excludes build artifacts, env files, and credentials
└── README.md           # Project documentation
