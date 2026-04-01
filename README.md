# Hays Healthcare DevOps Platform POC

Demonstrates a regulated healthcare DevOps platform covering ITIL service desk operations, InterSystems integration engine health monitoring, EMPI patient data quality validation, and Azure RBAC audit governance.

## What This POC Demonstrates

### ITIL Service Desk Engine (`ItilServiceDeskEngine`)
- Incident lifecycle: OPEN → IN_PROGRESS → RESOLVED → CLOSED
- P1–P4 priority SLA targets (60min to 10080min)
- Change management: STANDARD (auto-approved), NORMAL (CAB required), EMERGENCY
- Deployability gate: only approved or standard changes can be deployed

### Integration Engine Health Monitor (`IntegrationEngineMonitor`)
- Dead-letter message detection (any dead-letter triggers DEAD_LETTER status)
- SLA latency breach detection (avg ms > threshold → DEGRADED)
- Dead-letter takes priority over SLA breach
- Queue depth backlog check with configurable threshold

### EMPI Data Quality Validator (`EmpiDataQualityValidator`)
- Deterministic patient matching: NHS number (50%), DOB (25%), surname (15%), postcode (10%)
- CONFIRMED_DUPLICATE (≥0.80), POTENTIAL_DUPLICATE (≥0.50), UNIQUE (<0.50)
- Batch matching across patient registry

### Azure RBAC Auditor (`AzureRbacAuditor`)
- Detects NONE-access assignments (violations)
- Warns on ADMIN access via non-admin roles (least-privilege)
- Privilege escalation detection (ADMIN on 2+ resources)

## Running Tests

```bash
pip install -r requirements.txt
pytest tests/ -v
```

39 tests — all passing.

## Tech Stack

- Python 3.11 · pytest · Azure Pipelines
- InterSystems Health Share/Connect · EMPI · Azure RBAC · ITIL · SC Cleared
