"""
Tests for Hays Healthcare DevOps Platform POC
"""

import pytest
from healthcare.healthcare_devops import (
    ItilServiceDeskEngine,
    IntegrationEngineMonitor,
    EmpiDataQualityValidator,
    AzureRbacAuditor,
    ItilIncident,
    ItilChange,
    ItilPriority,
    ItilStatus,
    ChangeType,
    ChangeApprovalStatus,
    IntegrationEngineMetrics,
    MessageRoutingStatus,
    PatientRecord,
    EmpiMatchResult,
    AzureRbacAssignment,
    RbacAccessLevel,
)


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

@pytest.fixture
def itil():
    return ItilServiceDeskEngine()

@pytest.fixture
def monitor():
    return IntegrationEngineMonitor()

@pytest.fixture
def empi():
    return EmpiDataQualityValidator()

@pytest.fixture
def rbac():
    return AzureRbacAuditor()


def _incident(id="INC001", priority=ItilPriority.P2):
    return ItilIncident(id=id, title="Integration engine down", priority=priority)

def _change(id="CHG001", change_type=ChangeType.NORMAL):
    return ItilChange(id=id, title="Deploy Health Connect patch", change_type=change_type)

def _metrics(name="HL7_ADT", queue=100, processed=500, dead=0, avg_ms=200.0, sla_ms=500.0):
    return IntegrationEngineMetrics(
        pipeline_name=name, queue_depth=queue, messages_processed_last_hour=processed,
        dead_letter_count=dead, avg_processing_ms=avg_ms, sla_threshold_ms=sla_ms,
    )

def _patient(pid="P001", nhs="1234567890", surname="Smith", dob="1980-01-15", postcode="SW1A 1AA"):
    return PatientRecord(patient_id=pid, nhs_number=nhs, surname=surname,
                         date_of_birth=dob, postcode=postcode)

def _assignment(principal="svc-clinician", role="Clinician", resource="EMPI_DB",
                access=RbacAccessLevel.READ):
    return AzureRbacAssignment(principal_id="u1", principal_name=principal,
                               role=role, resource=resource, access_level=access)


# ---------------------------------------------------------------------------
# ITIL Service Desk Engine
# ---------------------------------------------------------------------------

class TestItilServiceDeskEngine:
    def test_assign_incident_sets_team(self, itil):
        inc = _incident()
        inc = itil.assign_incident(inc, "Platform Support")
        assert inc.assigned_team == "Platform Support"

    def test_assign_incident_sets_in_progress(self, itil):
        inc = _incident()
        inc = itil.assign_incident(inc, "Platform Support")
        assert inc.status == ItilStatus.IN_PROGRESS

    def test_resolve_incident(self, itil):
        inc = _incident()
        inc = itil.assign_incident(inc, "Platform Support")
        inc = itil.resolve_incident(inc, "Restarted Health Connect service.")
        assert inc.status == ItilStatus.RESOLVED
        assert inc.resolution_notes is not None

    def test_close_resolved_incident(self, itil):
        inc = _incident()
        inc = itil.assign_incident(inc, "Team A")
        inc = itil.resolve_incident(inc, "Fixed.")
        inc = itil.close_incident(inc)
        assert inc.status == ItilStatus.CLOSED

    def test_close_unresolved_raises(self, itil):
        inc = _incident()
        inc.status = ItilStatus.IN_PROGRESS
        with pytest.raises(ValueError, match="RESOLVED"):
            itil.close_incident(inc)

    def test_p1_sla_is_60_min(self, itil):
        assert itil.get_sla_minutes(ItilPriority.P1) == 60

    def test_p4_sla_is_longer_than_p1(self, itil):
        assert itil.get_sla_minutes(ItilPriority.P4) > itil.get_sla_minutes(ItilPriority.P1)

    def test_standard_change_auto_approved(self, itil):
        chg = _change(change_type=ChangeType.STANDARD)
        chg = itil.approve_change(chg, "nobody")
        assert chg.approval_status == ChangeApprovalStatus.APPROVED
        assert chg.approver == "AUTO-APPROVED"

    def test_normal_change_requires_approver(self, itil):
        chg = _change(change_type=ChangeType.NORMAL)
        chg = itil.approve_change(chg, "Jane Smith (CAB)")
        assert chg.approval_status == ChangeApprovalStatus.APPROVED
        assert chg.approver == "Jane Smith (CAB)"

    def test_reject_change_sets_reason(self, itil):
        chg = _change()
        chg = itil.reject_change(chg, "Insufficient testing evidence.")
        assert chg.approval_status == ChangeApprovalStatus.REJECTED
        assert chg.rejection_reason is not None

    def test_standard_change_deployable(self, itil):
        chg = _change(change_type=ChangeType.STANDARD)
        assert itil.is_change_deployable(chg) is True

    def test_pending_normal_not_deployable(self, itil):
        chg = _change(change_type=ChangeType.NORMAL)
        assert itil.is_change_deployable(chg) is False

    def test_approved_normal_deployable(self, itil):
        chg = _change(change_type=ChangeType.NORMAL)
        chg = itil.approve_change(chg, "Approver")
        assert itil.is_change_deployable(chg) is True


# ---------------------------------------------------------------------------
# Integration Engine Health Monitor
# ---------------------------------------------------------------------------

class TestIntegrationEngineMonitor:
    def test_healthy_pipeline(self, monitor):
        m = _metrics(dead=0, avg_ms=200.0, sla_ms=500.0)
        result = monitor.evaluate_health(m)
        assert result.status == MessageRoutingStatus.HEALTHY

    def test_dead_letter_triggers_alert(self, monitor):
        m = _metrics(dead=1)
        result = monitor.evaluate_health(m)
        assert result.status == MessageRoutingStatus.DEAD_LETTER

    def test_dead_letter_has_breach_reason(self, monitor):
        m = _metrics(dead=3)
        result = monitor.evaluate_health(m)
        assert result.breach_reason is not None
        assert "dead-letter" in result.breach_reason.lower()

    def test_sla_breach_returns_degraded(self, monitor):
        m = _metrics(dead=0, avg_ms=600.0, sla_ms=500.0)
        result = monitor.evaluate_health(m)
        assert result.status == MessageRoutingStatus.DEGRADED

    def test_dead_letter_takes_priority_over_sla(self, monitor):
        m = _metrics(dead=2, avg_ms=600.0, sla_ms=500.0)
        result = monitor.evaluate_health(m)
        assert result.status == MessageRoutingStatus.DEAD_LETTER

    def test_queue_backed_up_above_threshold(self, monitor):
        m = _metrics(queue=2000)
        assert monitor.is_queue_backed_up(m, threshold=1000) is True

    def test_queue_not_backed_up_below_threshold(self, monitor):
        m = _metrics(queue=500)
        assert monitor.is_queue_backed_up(m, threshold=1000) is False

    def test_batch_evaluate_returns_same_count(self, monitor):
        metrics = [_metrics(name=f"pipeline_{i}") for i in range(4)]
        results = monitor.batch_evaluate(metrics)
        assert len(results) == 4

    def test_count_unhealthy(self, monitor):
        metrics = [
            _metrics(name="p1", dead=0, avg_ms=100.0, sla_ms=500.0),
            _metrics(name="p2", dead=1),
            _metrics(name="p3", dead=0, avg_ms=600.0, sla_ms=500.0),
        ]
        results = monitor.batch_evaluate(metrics)
        assert monitor.count_unhealthy(results) == 2


# ---------------------------------------------------------------------------
# EMPI Data Quality Validator
# ---------------------------------------------------------------------------

class TestEmpiDataQualityValidator:
    def test_unique_patient(self, empi):
        p1 = _patient("P001", "1111111111", "Smith", "1980-01-01", "SW1A 1AA")
        p2 = _patient("P002", "9999999999", "Jones", "1975-06-15", "EC1A 1BB")
        decision = empi.match(p1, [p2])
        assert decision.match_result == EmpiMatchResult.UNIQUE

    def test_confirmed_duplicate_same_nhs_dob_surname(self, empi):
        p1 = _patient("P001", "1234567890", "Smith", "1980-01-15", "SW1A 1AA")
        p2 = _patient("P002", "1234567890", "Smith", "1980-01-15", "SW1A 1AA")
        decision = empi.match(p1, [p2])
        assert decision.match_result == EmpiMatchResult.CONFIRMED_DUPLICATE

    def test_potential_duplicate_partial_match(self, empi):
        p1 = _patient("P001", "1234567890", "Smith", "1980-01-15", "SW1A 1AA")
        p2 = _patient("P002", "1234567890", "Brown", "1990-05-20", "EC1A 2BB")
        # NHS matches (0.50) — above potential threshold 0.50 but below confirmed 0.80
        decision = empi.match(p1, [p2])
        assert decision.match_result in (EmpiMatchResult.POTENTIAL_DUPLICATE, EmpiMatchResult.CONFIRMED_DUPLICATE)

    def test_confirmed_duplicate_has_matched_with(self, empi):
        p1 = _patient("P001", "1234567890", "Smith", "1980-01-15", "SW1A 1AA")
        p2 = _patient("P002", "1234567890", "Smith", "1980-01-15", "SW1A 1AA")
        decision = empi.match(p1, [p2])
        assert decision.matched_with == "P002"

    def test_unique_has_no_matched_with(self, empi):
        p1 = _patient("P001", "1111111111", "Taylor", "1990-01-01", "EC1A 1BB")
        p2 = _patient("P002", "9999999999", "Davies", "1975-06-15", "WC2N 4JH")
        decision = empi.match(p1, [p2])
        assert decision.matched_with is None

    def test_confidence_score_range(self, empi):
        p1 = _patient("P001", "1234567890", "Smith", "1980-01-15", "SW1A 1AA")
        p2 = _patient("P002", "9999999999", "Jones", "1975-06-15", "EC1A 1BB")
        decision = empi.match(p1, [p2])
        assert 0.0 <= decision.confidence_score <= 1.0

    def test_batch_match_returns_same_count(self, empi):
        records = [
            _patient("P001", "1111111111", "A", "1980-01-01", "AA1"),
            _patient("P002", "2222222222", "B", "1985-02-02", "BB2"),
            _patient("P003", "3333333333", "C", "1990-03-03", "CC3"),
        ]
        decisions = empi.batch_match(records)
        assert len(decisions) == 3

    def test_count_duplicates(self, empi):
        records = [
            _patient("P001", "1234567890", "Smith", "1980-01-15", "SW1A 1AA"),
            _patient("P002", "1234567890", "Smith", "1980-01-15", "SW1A 1AA"),
            _patient("P003", "9999999999", "Jones", "1975-06-15", "EC1A 1BB"),
        ]
        decisions = empi.batch_match(records)
        assert empi.count_duplicates(decisions) >= 1


# ---------------------------------------------------------------------------
# Azure RBAC Auditor
# ---------------------------------------------------------------------------

class TestAzureRbacAuditor:
    def test_valid_read_assignment_compliant(self, rbac):
        a = _assignment(access=RbacAccessLevel.READ)
        result = rbac.audit_assignment(a)
        assert result.compliant is True
        assert result.violations == []

    def test_no_access_is_violation(self, rbac):
        a = _assignment(access=RbacAccessLevel.NONE)
        result = rbac.audit_assignment(a)
        assert result.compliant is False
        assert len(result.violations) > 0

    def test_admin_non_admin_role_warns(self, rbac):
        a = _assignment(role="Clinician", access=RbacAccessLevel.ADMIN)
        result = rbac.audit_assignment(a)
        assert result.compliant is True
        assert len(result.warnings) > 0

    def test_healthcare_admin_role_no_warning(self, rbac):
        a = _assignment(role="HEALTHCARE_ADMIN", access=RbacAccessLevel.ADMIN)
        result = rbac.audit_assignment(a)
        assert result.warnings == []

    def test_batch_audit_all_compliant(self, rbac):
        assignments = [
            _assignment("u1", "Clinician", "EMPI_DB", RbacAccessLevel.READ),
            _assignment("u2", "Engineer", "Integration_Engine", RbacAccessLevel.WRITE),
        ]
        results = rbac.audit_batch(assignments)
        assert rbac.all_compliant(results) is True

    def test_batch_audit_one_violation(self, rbac):
        assignments = [
            _assignment("u1", "Clinician", "EMPI_DB", RbacAccessLevel.READ),
            _assignment("u2", "Engineer", "Integration_Engine", RbacAccessLevel.NONE),
        ]
        results = rbac.audit_batch(assignments)
        assert rbac.all_compliant(results) is False

    def test_privilege_escalation_detected(self, rbac):
        assignments = [
            AzureRbacAssignment("u1", "svc-api", "Clinician", "EMPI_DB", RbacAccessLevel.ADMIN),
            AzureRbacAssignment("u1", "svc-api", "Clinician", "Integration_Engine", RbacAccessLevel.ADMIN),
        ]
        escalated = rbac.detect_privilege_escalation(assignments)
        assert "svc-api" in escalated

    def test_no_privilege_escalation(self, rbac):
        assignments = [
            AzureRbacAssignment("u1", "admin-user", "HEALTHCARE_ADMIN", "EMPI_DB", RbacAccessLevel.ADMIN),
        ]
        escalated = rbac.detect_privilege_escalation(assignments)
        assert len(escalated) == 0

    def test_all_compliant_empty_list(self, rbac):
        assert rbac.all_compliant([]) is True
