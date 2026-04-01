"""
Hays Healthcare DevOps Platform POC
Demonstrates:
  - ITIL service desk engine (incident/change/problem lifecycle)
  - Integration engine health monitor (HL7 queue depth, SLA tracking, dead-letter detection)
  - EMPI data quality validator (duplicate patient detection, merge rule evaluation)
  - Azure RBAC audit simulator (access governance for regulated healthcare environments)
"""

from __future__ import annotations
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Set
from enum import Enum
from datetime import datetime


# ---------------------------------------------------------------------------
# Enums
# ---------------------------------------------------------------------------

class ItilPriority(Enum):
    P1 = 1   # Critical — service down
    P2 = 2   # High — major degradation
    P3 = 3   # Medium — partial impact
    P4 = 4   # Low — minor/cosmetic


class ItilStatus(Enum):
    OPEN = "open"
    IN_PROGRESS = "in_progress"
    RESOLVED = "resolved"
    CLOSED = "closed"


class ChangeType(Enum):
    STANDARD = "standard"   # pre-approved, low risk
    NORMAL = "normal"       # CAB review required
    EMERGENCY = "emergency" # expedited, post-review


class ChangeApprovalStatus(Enum):
    PENDING = "pending"
    APPROVED = "approved"
    REJECTED = "rejected"


class MessageRoutingStatus(Enum):
    HEALTHY = "healthy"
    DEGRADED = "degraded"
    DEAD_LETTER = "dead_letter"


class EmpiMatchResult(Enum):
    UNIQUE = "unique"
    POTENTIAL_DUPLICATE = "potential_duplicate"
    CONFIRMED_DUPLICATE = "confirmed_duplicate"


class RbacAccessLevel(Enum):
    READ = "read"
    WRITE = "write"
    ADMIN = "admin"
    NONE = "none"


# ---------------------------------------------------------------------------
# Data classes
# ---------------------------------------------------------------------------

@dataclass
class ItilIncident:
    id: str
    title: str
    priority: ItilPriority
    status: ItilStatus = ItilStatus.OPEN
    assigned_team: Optional[str] = None
    resolution_notes: Optional[str] = None


@dataclass
class ItilChange:
    id: str
    title: str
    change_type: ChangeType
    approval_status: ChangeApprovalStatus = ChangeApprovalStatus.PENDING
    approver: Optional[str] = None
    rejection_reason: Optional[str] = None


@dataclass
class IntegrationEngineMetrics:
    pipeline_name: str
    queue_depth: int
    messages_processed_last_hour: int
    dead_letter_count: int
    avg_processing_ms: float
    sla_threshold_ms: float


@dataclass
class IntegrationHealthResult:
    pipeline_name: str
    status: MessageRoutingStatus
    dead_letter_count: int
    avg_processing_ms: float
    breach_reason: Optional[str] = None


@dataclass
class PatientRecord:
    patient_id: str
    nhs_number: str
    surname: str
    date_of_birth: str   # ISO format YYYY-MM-DD
    postcode: str


@dataclass
class EmpiMatchDecision:
    patient_id: str
    match_result: EmpiMatchResult
    matched_with: Optional[str]  # patient_id of duplicate if found
    confidence_score: float       # 0.0 – 1.0


@dataclass
class AzureRbacAssignment:
    principal_id: str
    principal_name: str
    role: str
    resource: str
    access_level: RbacAccessLevel


@dataclass
class RbacAuditResult:
    principal_name: str
    violations: List[str] = field(default_factory=list)
    warnings: List[str] = field(default_factory=list)
    compliant: bool = True


# ---------------------------------------------------------------------------
# ITIL Service Desk Engine
# ---------------------------------------------------------------------------

class ItilServiceDeskEngine:
    """
    Manages ITIL incident and change lifecycle for healthcare application support.
    """

    # SLA resolution targets in minutes per priority
    SLA_RESOLUTION_MINUTES = {
        ItilPriority.P1: 60,
        ItilPriority.P2: 240,
        ItilPriority.P3: 1440,
        ItilPriority.P4: 10080,
    }

    def assign_incident(self, incident: ItilIncident, team: str) -> ItilIncident:
        incident.assigned_team = team
        incident.status = ItilStatus.IN_PROGRESS
        return incident

    def resolve_incident(self, incident: ItilIncident, resolution_notes: str) -> ItilIncident:
        if incident.status == ItilStatus.CLOSED:
            return incident  # already closed — no-op
        incident.resolution_notes = resolution_notes
        incident.status = ItilStatus.RESOLVED
        return incident

    def close_incident(self, incident: ItilIncident) -> ItilIncident:
        if incident.status != ItilStatus.RESOLVED:
            raise ValueError(
                f"Cannot close incident {incident.id} — must be RESOLVED first (current: {incident.status.value})."
            )
        incident.status = ItilStatus.CLOSED
        return incident

    def get_sla_minutes(self, priority: ItilPriority) -> int:
        return self.SLA_RESOLUTION_MINUTES[priority]

    def approve_change(self, change: ItilChange, approver: str) -> ItilChange:
        if change.change_type == ChangeType.STANDARD:
            # Standard changes are pre-approved — no CAB review needed
            change.approval_status = ChangeApprovalStatus.APPROVED
            change.approver = "AUTO-APPROVED"
            return change
        change.approval_status = ChangeApprovalStatus.APPROVED
        change.approver = approver
        return change

    def reject_change(self, change: ItilChange, reason: str) -> ItilChange:
        change.approval_status = ChangeApprovalStatus.REJECTED
        change.rejection_reason = reason
        return change

    def is_change_deployable(self, change: ItilChange) -> bool:
        """Returns True only if approved or standard (auto-approved)."""
        if change.change_type == ChangeType.STANDARD:
            return True
        return change.approval_status == ChangeApprovalStatus.APPROVED


# ---------------------------------------------------------------------------
# Integration Engine Health Monitor
# ---------------------------------------------------------------------------

class IntegrationEngineMonitor:
    """
    Monitors InterSystems Health Connect integration engine pipeline health.
    Detects dead-letter buildup and SLA latency breaches.
    """

    DEAD_LETTER_ALERT_THRESHOLD = 0  # any dead-letter is alertable

    def evaluate_health(self, metrics: IntegrationEngineMetrics) -> IntegrationHealthResult:
        if metrics.dead_letter_count > self.DEAD_LETTER_ALERT_THRESHOLD:
            return IntegrationHealthResult(
                pipeline_name=metrics.pipeline_name,
                status=MessageRoutingStatus.DEAD_LETTER,
                dead_letter_count=metrics.dead_letter_count,
                avg_processing_ms=metrics.avg_processing_ms,
                breach_reason=(
                    f"{metrics.dead_letter_count} dead-letter message(s) detected "
                    f"in pipeline '{metrics.pipeline_name}' — clinical data may be lost."
                ),
            )

        if metrics.avg_processing_ms > metrics.sla_threshold_ms:
            return IntegrationHealthResult(
                pipeline_name=metrics.pipeline_name,
                status=MessageRoutingStatus.DEGRADED,
                dead_letter_count=0,
                avg_processing_ms=metrics.avg_processing_ms,
                breach_reason=(
                    f"Avg processing time {metrics.avg_processing_ms:.0f}ms exceeds "
                    f"SLA threshold {metrics.sla_threshold_ms:.0f}ms."
                ),
            )

        return IntegrationHealthResult(
            pipeline_name=metrics.pipeline_name,
            status=MessageRoutingStatus.HEALTHY,
            dead_letter_count=0,
            avg_processing_ms=metrics.avg_processing_ms,
        )

    def is_queue_backed_up(self, metrics: IntegrationEngineMetrics, threshold: int = 1000) -> bool:
        return metrics.queue_depth > threshold

    def batch_evaluate(
        self, metrics_list: List[IntegrationEngineMetrics]
    ) -> List[IntegrationHealthResult]:
        return [self.evaluate_health(m) for m in metrics_list]

    def count_unhealthy(self, results: List[IntegrationHealthResult]) -> int:
        return sum(1 for r in results if r.status != MessageRoutingStatus.HEALTHY)


# ---------------------------------------------------------------------------
# EMPI Data Quality Validator
# ---------------------------------------------------------------------------

class EmpiDataQualityValidator:
    """
    Validates Enterprise Master Patient Index records.
    Detects potential and confirmed duplicate patients using deterministic matching rules.
    """

    # Weights for each matching attribute
    NHS_WEIGHT = 0.50
    DOB_WEIGHT = 0.25
    SURNAME_WEIGHT = 0.15
    POSTCODE_WEIGHT = 0.10

    CONFIRMED_THRESHOLD = 0.80
    POTENTIAL_THRESHOLD = 0.50

    def _compute_score(self, a: PatientRecord, b: PatientRecord) -> float:
        score = 0.0
        if a.nhs_number and b.nhs_number and a.nhs_number == b.nhs_number:
            score += self.NHS_WEIGHT
        if a.date_of_birth == b.date_of_birth:
            score += self.DOB_WEIGHT
        if a.surname.lower() == b.surname.lower():
            score += self.SURNAME_WEIGHT
        if a.postcode.replace(" ", "").lower() == b.postcode.replace(" ", "").lower():
            score += self.POSTCODE_WEIGHT
        return round(score, 2)

    def match(self, record: PatientRecord, existing: List[PatientRecord]) -> EmpiMatchDecision:
        best_score = 0.0
        best_match_id = None

        for candidate in existing:
            if candidate.patient_id == record.patient_id:
                continue
            score = self._compute_score(record, candidate)
            if score > best_score:
                best_score = score
                best_match_id = candidate.patient_id

        if best_score >= self.CONFIRMED_THRESHOLD:
            return EmpiMatchDecision(
                patient_id=record.patient_id,
                match_result=EmpiMatchResult.CONFIRMED_DUPLICATE,
                matched_with=best_match_id,
                confidence_score=best_score,
            )
        if best_score >= self.POTENTIAL_THRESHOLD:
            return EmpiMatchDecision(
                patient_id=record.patient_id,
                match_result=EmpiMatchResult.POTENTIAL_DUPLICATE,
                matched_with=best_match_id,
                confidence_score=best_score,
            )
        return EmpiMatchDecision(
            patient_id=record.patient_id,
            match_result=EmpiMatchResult.UNIQUE,
            matched_with=None,
            confidence_score=best_score,
        )

    def batch_match(
        self, records: List[PatientRecord]
    ) -> List[EmpiMatchDecision]:
        results = []
        for i, record in enumerate(records):
            others = records[:i] + records[i+1:]
            results.append(self.match(record, others))
        return results

    def count_duplicates(self, decisions: List[EmpiMatchDecision]) -> int:
        return sum(
            1 for d in decisions
            if d.match_result in (EmpiMatchResult.CONFIRMED_DUPLICATE, EmpiMatchResult.POTENTIAL_DUPLICATE)
        )


# ---------------------------------------------------------------------------
# Azure RBAC Audit Simulator
# ---------------------------------------------------------------------------

class AzureRbacAuditor:
    """
    Audits Azure RBAC assignments for healthcare environments.
    Detects over-privileged access and missing assignments.
    """

    HEALTHCARE_ADMIN_ROLES = {"Global Administrator", "Subscription Owner", "HEALTHCARE_ADMIN"}

    def audit_assignment(
        self, assignment: AzureRbacAssignment
    ) -> RbacAuditResult:
        violations: List[str] = []
        warnings: List[str] = []

        if assignment.access_level == RbacAccessLevel.NONE:
            violations.append(
                f"Principal '{assignment.principal_name}' has no access on '{assignment.resource}' "
                "— assignment is ineffective."
            )

        if (assignment.access_level == RbacAccessLevel.ADMIN and
                assignment.role not in self.HEALTHCARE_ADMIN_ROLES):
            warnings.append(
                f"Principal '{assignment.principal_name}' has ADMIN access on '{assignment.resource}' "
                f"via non-admin role '{assignment.role}' — review for least-privilege compliance."
            )

        return RbacAuditResult(
            principal_name=assignment.principal_name,
            violations=violations,
            warnings=warnings,
            compliant=len(violations) == 0,
        )

    def audit_batch(
        self, assignments: List[AzureRbacAssignment]
    ) -> List[RbacAuditResult]:
        return [self.audit_assignment(a) for a in assignments]

    def all_compliant(self, results: List[RbacAuditResult]) -> bool:
        return all(r.compliant for r in results)

    def detect_privilege_escalation(
        self, assignments: List[AzureRbacAssignment]
    ) -> List[str]:
        """Returns principal names that have ADMIN on more than one resource."""
        admin_counts: Dict[str, int] = {}
        for a in assignments:
            if a.access_level == RbacAccessLevel.ADMIN:
                admin_counts[a.principal_name] = admin_counts.get(a.principal_name, 0) + 1
        return [name for name, count in admin_counts.items() if count > 1]
