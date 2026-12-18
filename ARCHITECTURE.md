---

### `ARCHITECTURE.md`
```markdown
# PulseGuard Architecture

## High-Level Flow
```text
[ User Browser ]
       │
       ▼
[ AWS Amplify / Static Frontend (index.html) ]
       │  HTTPS (CORS)
       ▼
[ AWS Lambda Function URL ]
       │
       ▼
[ AWS Lambda: PulseGuardAPI (Python 3.12) ] ◄── [ Amazon EventBridge: rate(5 minutes) ]
       │
       ├──► [ Amazon DynamoDB: PulseGuardMonitors ] (Provisioned: 5 RCU / 5 WCU)
       ├──► [ Amazon CloudWatch ] (Custom Latency Metrics, Namespace: PulseGuard)
       └──► [ Amazon SNS ] (Optional Downtime Email Alerts)
