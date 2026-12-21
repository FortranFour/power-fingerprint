"""Sensor platform for Power Fingerprint."""
from __future__ import annotations

import time
from typing import Any

from homeassistant.components.sensor import SensorDeviceClass, SensorEntity, SensorStateClass
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import PERCENTAGE, UnitOfEnergy, UnitOfPower
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .coordinator import PowerFingerprintCoordinator
from .entity import PowerFingerprintEntity
from .naming import source_display_name


# Learning status publishes about every 5 s, and most of its attributes are live
# diagnostics (sample counts, report ages, rolling medians, entity lists) that
# differ on every publish. Recording them stored a new attribute row each time,
# about 2 GB in ten days on a large installation. Only these slowly changing
# counts are recorded; every attribute remains available in the live state.
LEARNING_STATUS_RECORDED_ATTRIBUTES = frozenset(
    {
        "learned_profile_ready_count",
        "not_yet_learned_count",
        "fixed_placeholder_count",
        "fixed_locked_count",
        "total_meter_count",
        "energy_dashboard_exported_count",
        "powercalc_exported_count",
        "unified_model_version",
    }
)

# Every attribute LearningStatusSensor publishes, in publication order. A
# regression test keeps this in step with extra_state_attributes so that a new
# diagnostic cannot reach the recorder unnoticed.
LEARNING_STATUS_ATTRIBUTES = (
    "learned_profile_ready_count",
    "not_yet_learned_count",
    "fixed_placeholder_count",
    "fixed_locked_count",
    "accepted_observations",
    "rejected_observations",
    "concurrent_decomposed_observations",
    "coverage_percent",
    "validated_coverage_percent",
    "potential_coverage_percent",
    "validated_runtime_power_w",
    "candidate_runtime_power_w",
    "candidate_profile_power_w",
    "source_power_w",
    "missing_meters",
    "stale_meters",
    "quarantined_meters",
    "recovering_meters",
    "active_meter_count",
    "total_meter_count",
    "quarantined_meter_risk_w",
    "samples_last_60s",
    "source_reports_last_60s",
    "source_report_age_seconds",
    "source_report_interval_seconds",
    "ordinary_edge_timeout_seconds",
    "learning_blocker_counts",
    "valid_samples_last_60s",
    "residual_median_60s",
    "residual_mad_60s",
    "meter_transition_threshold_w",
    "meter_transition_guard_seconds",
    "meter_transients_last_60s",
    "rejection_reasons",
    "session_accepted_observations",
    "session_rejected_observations",
    "session_rejection_reasons",
    "last_observation",
    "calibrating_entity",
    "calibration_phase",
    "calibration_campaign_level_pct",
    "calibration_batch_running",
    "calibration_batch_stop_requested",
    "calibration_batch_status",
    "calibration_batch_started_at",
    "calibration_batch_total",
    "calibration_batch_completed",
    "calibration_batch_validated",
    "calibration_batch_failed",
    "calibration_batch_skipped",
    "calibration_batch_retried",
    "calibration_batch_current_entity",
    "calibration_batch_last_result",
    "selected_calibration_last_result",
    "calibration_batch_candidate_count",
    "calibration_batch_candidates",
    "calibration_batch_results",
    "calibration_batch_outcome_counts",
    "inverter_running",
    "unified_model_version",
    "auto_export_energy_dashboard",
    "energy_dashboard_ready_count",
    "energy_dashboard_exported_count",
    "energy_dashboard_ready_entities",
    "energy_dashboard_exported_entities",
    "energy_dashboard_sync_error",
    "powercalc_graduation_eligible_count",
    "powercalc_graduation_eligible_entities",
    "powercalc_exported_count",
    "powercalc_exported_entities",
    "powercalc_active_count",
    "powercalc_active_entities",
    "powercalc_pending_handoff_entities",
    "profile_lifecycle_counts",
    "profile_learning_entities",
    "profile_candidate_entities",
    "profile_validated_entities",
    "profile_native_entities",
    "profile_audit_entities",
    "profile_drift_entities",
    "profile_retraining_entities",
    "powercalc_last_export",
    "runtime_profile_fallback_active_count",
    "energy_outlier_filtered_count",
    "energy_outlier_filtered_entities",
    "fixed_power_target",
    "fixed_power_target_attributes",
    "manual_fixed_count",
    "manual_fixed_placeholder_entities",
    "manual_fixed_locked_entities",
    "outdoor_block_entities",
    "outdoor_block_active",
    "outdoor_block_power_w",
    "outdoor_block_energy_kwh",
    "outdoor_block_legacy_energy_kwh",
    "outdoor_block_sample_count",
    "outdoor_block_mode",
    "outdoor_ensemble_mature",
    "outdoor_ensemble_confidence",
    "outdoor_ensemble_equation_count",
    "outdoor_ensemble_unique_signature_count",
    "outdoor_ensemble_rejected_equations",
    "outdoor_ensemble_rank",
    "outdoor_ensemble_required_rank",
    "outdoor_ensemble_rmse_w",
    "outdoor_ensemble_member_power_w",
    "outdoor_ensemble_member_evidence",
    "outdoor_ensemble_predicted_total_w",
    "outdoor_ensemble_individual_identified_w",
)


# Attributes of the per-device sensors (coordinator.device_runtime_attributes),
# in publication order. Evidence totals, confidence scores, audit counts and
# suggestions move with every sample; only what describes the device's role is
# recorded. A regression test keeps this list in step with the coordinator.
DEVICE_RUNTIME_ATTRIBUTES = (
    "model_version", "sample_count", "sanity_prior_usable", "learned_full_power_w",
    "confidence", "confidence_score", "status", "quality", "validation_channel",
    "channel_validation_status", "expected_range_w", "validated_sessions",
    "historical_validated_cycles", "rejected_sessions", "readiness_credit",
    "historical_readiness_credit", "readiness_evidence_total", "readiness_required_evidence",
    "readiness_profile_quality", "readiness_reasons", "learned_profile_ready",
    "learning_readiness_reasons", "weighted_soft_evidence", "soft_evidence_power_w",
    "soft_evidence_ci_low_w", "soft_evidence_ci_high_w", "energy_dashboard_ready",
    "energy_dashboard_exported", "profile_lifecycle", "manual_fixed_mode",
    "manual_fixed_power_w", "manual_fixed_suggested_power_w", "manual_fixed_suggestion_source",
    "manual_fixed_monitoring_for_improvement", "runtime_provider", "powercalc_profile_type",
    "powercalc_handoff_status", "powercalc_power_sensor", "powercalc_energy_sensor",
    "audit_observations", "audit_good", "audit_bad", "audit_last_error_pct",
    "rich_session_count", "runtime_profile_fallback_active", "energy_outlier_filtered_count",
    "active_calibration_allowed",
)
DEVICE_RUNTIME_RECORDED_ATTRIBUTES = frozenset(
    {
        "model_version", "confidence", "status", "learned_profile_ready",
        "energy_dashboard_ready", "energy_dashboard_exported", "profile_lifecycle",
        "manual_fixed_mode", "runtime_provider", "powercalc_handoff_status",
    }
)
DEVICE_RUNTIME_UNRECORDED_ATTRIBUTES = (
    frozenset(DEVICE_RUNTIME_ATTRIBUTES) - DEVICE_RUNTIME_RECORDED_ATTRIBUTES
)

# coordinator.outdoor_ensemble_attributes; the solver's working figures are not recorded.
OUTDOOR_ENSEMBLE_ATTRIBUTES = (
    "mode", "mature", "confidence", "equation_count", "unique_signature_count",
    "rejected_equations", "rank", "required_rank", "rmse_w", "legacy_energy_kwh",
    "member_power_w", "member_evidence", "predicted_total_w", "individual_identified_w",
)
OUTDOOR_ENSEMBLE_RECORDED_ATTRIBUTES = frozenset({"mode", "mature", "required_rank"})


def _round(value: float | None, digits: int) -> float | None:
    return None if value is None else round(float(value), digits)


def _power_moved(old: Any, new: Any) -> bool:
    """A power change worth a new state: 1 W or 2 %, whichever is larger."""
    if old is None or new is None:
        return old != new
    return abs(new - old) >= max(1.0, 0.02 * max(abs(old), abs(new)))


class PowerFingerprintSensor(PowerFingerprintEntity, SensorEntity):
    """Writes a new state only when it means something.

    The coordinator publishes every 5 s. Home Assistant stores a row each time a
    state or any attribute changes, so without this every published float wobble
    and every live diagnostic became a database row. A state is written at once
    when availability, the value (beyond the sensor's own threshold) or a
    recorded attribute changes; smaller changes and changes of unrecorded live
    attributes are written at most once per heartbeat.
    """

    _pf_heartbeat_s = 600.0
    _pf_last: tuple | None = None

    def _pf_moved(self, old: Any, new: Any) -> bool:
        return old != new

    @callback
    def _handle_coordinator_update(self) -> None:
        value = self.native_value
        attrs = dict(getattr(self, "extra_state_attributes", None) or {})
        skip = getattr(self, "_unrecorded_attributes", frozenset())
        recorded = {k: v for k, v in attrs.items() if k not in skip}
        available = self.available
        now = time.monotonic()
        last = self._pf_last
        if last is not None:
            old_value, old_recorded, old_attrs, old_available, written = last
            material = (
                available != old_available
                or recorded != old_recorded
                or self._pf_moved(old_value, value)
            )
            if not material and not (
                (value != old_value or attrs != old_attrs)
                and now - written >= self._pf_heartbeat_s
            ):
                return
        self._pf_last = (value, recorded, attrs, available, now)
        self.async_write_ha_state()


class _PowerSensor(PowerFingerprintSensor):
    _pf_heartbeat_s = 60.0

    def _pf_moved(self, old: Any, new: Any) -> bool:
        return _power_moved(old, new)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up sensors."""
    coordinator: PowerFingerprintCoordinator = entry.runtime_data
    entities: list[SensorEntity] = [
        GlobalPowerSensor(coordinator, "metered", "Metered power", "metered_power_w"),
        GlobalPowerSensor(coordinator, "residual", "Unmetered residual power", "residual_power_w"),
        GlobalPowerSensor(coordinator, "fingerprinted", "Fingerprint identified power", "fingerprinted_power_w"),
        GlobalPowerSensor(coordinator, "unexplained", "Unexplained power", "unexplained_power_w"),
        CoverageSensor(coordinator),
        LearningStatusSensor(coordinator),
        LiveIsolationSummarySensor(coordinator),
        OutdoorBlockPowerSensor(coordinator),
        OutdoorBlockEnergySensor(coordinator),
    ]
    for eid in coordinator.tracked_entities:
        entities.append(DevicePowerSensor(coordinator, eid))
        entities.append(DeviceEnergySensor(coordinator, eid))
        entities.append(IsolatedPowerSensor(coordinator, eid))
        entities.append(IsolatedEnergySensor(coordinator, eid))
    async_add_entities(entities)


class GlobalPowerSensor(_PowerSensor):
    """One global power accounting sensor."""

    _attr_device_class = SensorDeviceClass.POWER
    _attr_state_class = SensorStateClass.MEASUREMENT
    _attr_native_unit_of_measurement = UnitOfPower.WATT
    _attr_suggested_display_precision = 0

    def __init__(self, coordinator, key: str, name: str, data_key: str) -> None:
        super().__init__(coordinator)
        self._data_key = data_key
        self._attr_name = name
        self._attr_unique_id = f"{coordinator.entry.entry_id}_{key}_power"

    @property
    def native_value(self) -> float | None:
        return _round(self.coordinator.data.get(self._data_key), 1) if self.coordinator.data else None


class CoverageSensor(PowerFingerprintSensor):
    """How much of residual power is currently identified."""

    _pf_heartbeat_s = 300.0

    def _pf_moved(self, old: Any, new: Any) -> bool:
        if old is None or new is None:
            return old != new
        return abs(new - old) >= 0.5

    _attr_native_unit_of_measurement = PERCENTAGE
    _attr_state_class = SensorStateClass.MEASUREMENT
    _attr_suggested_display_precision = 1
    _attr_icon = "mdi:chart-donut"

    def __init__(self, coordinator) -> None:
        super().__init__(coordinator)
        self._attr_name = "Fingerprint coverage"
        self._attr_unique_id = f"{coordinator.entry.entry_id}_coverage"

    @property
    def native_value(self) -> float | None:
        if not self.coordinator.data:
            return None
        value = self.coordinator.data.get("coverage_percent")
        return round(float(value), 1) if value is not None else None


class LiveIsolationSummarySensor(PowerFingerprintSensor):
    """Small dashboard summary that changes only when its counts/status change."""

    _attr_icon = "mdi:fingerprint"

    def __init__(self, coordinator) -> None:
        super().__init__(coordinator)
        self._attr_name = "Live isolation summary"
        self._attr_unique_id = f"{coordinator.entry.entry_id}_live_isolation_summary"

    @property
    def native_value(self) -> int:
        summary = (self.coordinator.data or {}).get("live_isolation_summary", {})
        return int(summary.get("ready_count", 0))

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        return dict((self.coordinator.data or {}).get("live_isolation_summary", {}))


class LearningStatusSensor(PowerFingerprintSensor):
    """Human-readable learning diagnostics."""

    # The live diagnostics refresh dashboards once a minute; the state and the
    # recorded counts are written as soon as they change.
    _pf_heartbeat_s = 60.0

    _attr_icon = "mdi:brain"
    _unrecorded_attributes = (
        frozenset(LEARNING_STATUS_ATTRIBUTES) - LEARNING_STATUS_RECORDED_ATTRIBUTES
    )

    def __init__(self, coordinator) -> None:
        super().__init__(coordinator)
        self._attr_name = "Learning status"
        self._attr_unique_id = f"{coordinator.entry.entry_id}_learning_status"

    @property
    def native_value(self) -> str:
        if not self.coordinator.learning_enabled:
            return "paused"
        if self.coordinator.calibration_batch_running:
            return "calibrating_batch"
        if self.coordinator.calibrating_entity:
            return "calibrating"
        data = self.coordinator.data or {}
        if data.get("source_power_w") is None:
            return "waiting_for_source"
        if self.coordinator.quarantined_meters:
            return "learning_with_quarantined_meters"
        if self.coordinator.stale_meters or self.coordinator.recovering_meters:
            return "learning_with_degraded_meter_data"
        return "learning"

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        data = self.coordinator.data or {}
        summary = data.get("live_isolation_summary", {})
        return {
            "learned_profile_ready_count": summary.get("learned_ready_count", 0),
            "not_yet_learned_count": summary.get("not_yet_learned_count", 0),
            "fixed_placeholder_count": summary.get("placeholder_count", 0),
            "fixed_locked_count": summary.get("locked_count", 0),
            "accepted_observations": data.get("accepted_observations", 0),
            "rejected_observations": data.get("rejected_observations", 0),
            "concurrent_decomposed_observations": data.get("concurrent_decomposed_observations", 0),
            "coverage_percent": data.get("coverage_percent", 0.0),
            "validated_coverage_percent": data.get("validated_coverage_percent", 0.0),
            "potential_coverage_percent": data.get("potential_coverage_percent", 0.0),
            "validated_runtime_power_w": data.get("validated_runtime_power_w", 0.0),
            "candidate_runtime_power_w": data.get("candidate_runtime_power_w", 0.0),
            "candidate_profile_power_w": data.get("candidate_profile_power_w", 0.0),
            "source_power_w": data.get("source_power_w"),
            "missing_meters": data.get("missing_meters", []),
            "stale_meters": data.get("stale_meters", []),
            "quarantined_meters": data.get("quarantined_meters", []),
            "recovering_meters": data.get("recovering_meters", []),
            "active_meter_count": data.get("active_meter_count", 0),
            "total_meter_count": data.get("total_meter_count", 0),
            "quarantined_meter_risk_w": data.get("quarantined_meter_risk_w", 0.0),
            "samples_last_60s": data.get("samples_last_60s", 0),
            "source_reports_last_60s": data.get("source_reports_last_60s", 0),
            "source_report_age_seconds": data.get("source_report_age_seconds"),
            "source_report_interval_seconds": data.get("source_report_interval_seconds"),
            "ordinary_edge_timeout_seconds": data.get("ordinary_edge_timeout_seconds"),
            "learning_blocker_counts": data.get("learning_blocker_counts", {}),
            "valid_samples_last_60s": data.get("valid_samples_last_60s", 0),
            "residual_median_60s": data.get("residual_median_60s"),
            "residual_mad_60s": data.get("residual_mad_60s"),
            "meter_transition_threshold_w": data.get("meter_transition_threshold_w"),
            "meter_transition_guard_seconds": data.get("meter_transition_guard_seconds"),
            "meter_transients_last_60s": data.get("meter_transients_last_60s", 0),
            "rejection_reasons": data.get("rejection_reasons", {}),
            "session_accepted_observations": data.get("session_accepted_observations", 0),
            "session_rejected_observations": data.get("session_rejected_observations", 0),
            "session_rejection_reasons": data.get("session_rejection_reasons", {}),
            "last_observation": data.get("last_observation"),
            "calibrating_entity": data.get("calibrating_entity"),
            "calibration_phase": data.get("calibration_phase"),
            "calibration_campaign_level_pct": data.get("calibration_campaign_level_pct"),
            "calibration_batch_running": data.get("calibration_batch_running", False),
            "calibration_batch_stop_requested": data.get("calibration_batch_stop_requested", False),
            "calibration_batch_status": data.get("calibration_batch_status"),
            "calibration_batch_started_at": data.get("calibration_batch_started_at"),
            "calibration_batch_total": data.get("calibration_batch_total", 0),
            "calibration_batch_completed": data.get("calibration_batch_completed", 0),
            "calibration_batch_validated": data.get("calibration_batch_validated", 0),
            "calibration_batch_failed": data.get("calibration_batch_failed", 0),
            "calibration_batch_skipped": data.get("calibration_batch_skipped", 0),
            "calibration_batch_retried": data.get("calibration_batch_retried", 0),
            "calibration_batch_current_entity": data.get("calibration_batch_current_entity"),
            "calibration_batch_last_result": data.get("calibration_batch_last_result"),
            "selected_calibration_last_result": data.get("selected_calibration_last_result"),
            "calibration_batch_candidate_count": data.get("calibration_batch_candidate_count", 0),
            "calibration_batch_candidates": data.get("calibration_batch_candidates", []),
            "calibration_batch_results": data.get("calibration_batch_results", []),
            "calibration_batch_outcome_counts": data.get("calibration_batch_outcome_counts", {}),
            "inverter_running": data.get("inverter_running"),
            "unified_model_version": data.get("unified_model_version"),
            "auto_export_energy_dashboard": data.get("auto_export_energy_dashboard"),
            "energy_dashboard_ready_count": data.get("energy_dashboard_ready_count", 0),
            "energy_dashboard_exported_count": data.get("energy_dashboard_exported_count", 0),
            "energy_dashboard_ready_entities": data.get("energy_dashboard_ready_entities", []),
            "energy_dashboard_exported_entities": data.get("energy_dashboard_exported_entities", []),
            "energy_dashboard_sync_error": data.get("energy_dashboard_sync_error"),
            "powercalc_graduation_eligible_count": data.get("powercalc_graduation_eligible_count", 0),
            "powercalc_graduation_eligible_entities": data.get("powercalc_graduation_eligible_entities", []),
            "powercalc_exported_count": data.get("powercalc_exported_count", 0),
            "powercalc_exported_entities": data.get("powercalc_exported_entities", []),
            "powercalc_active_count": data.get("powercalc_active_count", 0),
            "powercalc_active_entities": data.get("powercalc_active_entities", []),
            "powercalc_pending_handoff_entities": data.get("powercalc_pending_handoff_entities", []),
            "profile_lifecycle_counts": data.get("profile_lifecycle_counts", {}),
            "profile_learning_entities": data.get("profile_learning_entities", []),
            "profile_candidate_entities": data.get("profile_candidate_entities", []),
            "profile_validated_entities": data.get("profile_validated_entities", []),
            "profile_native_entities": data.get("profile_native_entities", []),
            "profile_audit_entities": data.get("profile_audit_entities", []),
            "profile_drift_entities": data.get("profile_drift_entities", []),
            "profile_retraining_entities": data.get("profile_retraining_entities", []),
            "powercalc_last_export": data.get("powercalc_last_export"),
            "runtime_profile_fallback_active_count": data.get("runtime_profile_fallback_active_count", 0),
            "energy_outlier_filtered_count": data.get("energy_outlier_filtered_count", 0),
            "energy_outlier_filtered_entities": data.get("energy_outlier_filtered_entities", []),
            "fixed_power_target": data.get("fixed_power_target"),
            "fixed_power_target_attributes": data.get("fixed_power_target_attributes", {}),
            "manual_fixed_count": data.get("manual_fixed_count", 0),
            "manual_fixed_placeholder_entities": data.get("manual_fixed_placeholder_entities", []),
            "manual_fixed_locked_entities": data.get("manual_fixed_locked_entities", []),
            "outdoor_block_entities": data.get("outdoor_block_entities", []),
            "outdoor_block_active": data.get("outdoor_block_active", False),
            "outdoor_block_power_w": data.get("outdoor_block_power_w", 0.0),
            "outdoor_block_energy_kwh": data.get("outdoor_block_energy_kwh", 0.0),
            "outdoor_block_legacy_energy_kwh": data.get("outdoor_block_legacy_energy_kwh", 0.0),
            "outdoor_block_sample_count": data.get("outdoor_block_sample_count", 0),
            "outdoor_block_mode": data.get("outdoor_block_mode", "idle"),
            "outdoor_ensemble_mature": data.get("outdoor_ensemble_mature", False),
            "outdoor_ensemble_confidence": data.get("outdoor_ensemble_confidence", 0.0),
            "outdoor_ensemble_equation_count": data.get("outdoor_ensemble_equation_count", 0),
            "outdoor_ensemble_unique_signature_count": data.get("outdoor_ensemble_unique_signature_count", 0),
            "outdoor_ensemble_rejected_equations": data.get("outdoor_ensemble_rejected_equations", {}),
            "outdoor_ensemble_rank": data.get("outdoor_ensemble_rank", 0),
            "outdoor_ensemble_required_rank": data.get("outdoor_ensemble_required_rank", 0),
            "outdoor_ensemble_rmse_w": data.get("outdoor_ensemble_rmse_w"),
            "outdoor_ensemble_member_power_w": data.get("outdoor_ensemble_member_power_w", {}),
            "outdoor_ensemble_member_evidence": data.get("outdoor_ensemble_member_evidence", {}),
            "outdoor_ensemble_predicted_total_w": data.get("outdoor_ensemble_predicted_total_w", 0.0),
            "outdoor_ensemble_individual_identified_w": data.get("outdoor_ensemble_individual_identified_w", 0.0),
        }


class OutdoorBlockPowerSensor(_PowerSensor):
    """Aggregate residual assigned to the stable nighttime outdoor-light block."""
    _unrecorded_attributes = frozenset(OUTDOOR_ENSEMBLE_ATTRIBUTES) - OUTDOOR_ENSEMBLE_RECORDED_ATTRIBUTES
    _attr_name = "Outdoor lighting block power"
    _attr_icon = "mdi:outdoor-lamp"
    _attr_device_class = SensorDeviceClass.POWER
    _attr_state_class = SensorStateClass.MEASUREMENT
    _attr_native_unit_of_measurement = UnitOfPower.WATT

    def __init__(self, coordinator) -> None:
        super().__init__(coordinator)
        self._attr_unique_id = f"{coordinator.entry.entry_id}_outdoor_block_power"

    @property
    def native_value(self) -> float:
        return _round(self.coordinator.outdoor_block_power_w, 1)

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        return {
            "members": list(self.coordinator.outdoor_block_entities),
            "aggregate_constraint": True,
            **self.coordinator.outdoor_ensemble_attributes,
        }


class OutdoorBlockEnergySensor(PowerFingerprintSensor):
    """Energy integrated from aggregate outdoor-block attribution."""
    _unrecorded_attributes = frozenset(OUTDOOR_ENSEMBLE_ATTRIBUTES) - OUTDOOR_ENSEMBLE_RECORDED_ATTRIBUTES
    _attr_name = "Outdoor lighting block energy"
    _attr_icon = "mdi:lightning-bolt"
    _attr_device_class = SensorDeviceClass.ENERGY
    _attr_state_class = SensorStateClass.TOTAL_INCREASING
    _attr_native_unit_of_measurement = UnitOfEnergy.KILO_WATT_HOUR

    def __init__(self, coordinator) -> None:
        super().__init__(coordinator)
        self._attr_unique_id = f"{coordinator.entry.entry_id}_outdoor_block_energy"

    @property
    def native_value(self) -> float:
        return _round(self.coordinator.outdoor_block_energy_kwh, 3)

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        return {
            "members": list(self.coordinator.outdoor_block_entities),
            "aggregate_constraint": True,
            **self.coordinator.outdoor_ensemble_attributes,
        }


class DevicePowerSensor(_PowerSensor):
    """Deprecated power alias retained for entity-registry compatibility."""

    _attr_entity_registry_enabled_default = False
    _attr_device_class = SensorDeviceClass.POWER
    _attr_state_class = SensorStateClass.MEASUREMENT
    _attr_native_unit_of_measurement = UnitOfPower.WATT
    _attr_suggested_display_precision = 0

    def __init__(self, coordinator, source_entity: str) -> None:
        super().__init__(coordinator)
        self.source_entity = source_entity
        key = coordinator.source_registry_key(source_entity)
        self._attr_unique_id = f"{coordinator.entry.entry_id}_{key}_estimated_power"

    @property
    def name(self) -> str:
        """Return a name that follows source-entity renames."""
        return f"{source_display_name(self.coordinator.hass, self.source_entity)} estimated power"

    @property
    def native_value(self) -> float:
        return _round(self.coordinator.device_power_w(self.source_entity), 1)

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        power_entity, _energy_entity = self.coordinator._canonical_sensor_entity_ids(self.source_entity)
        return {
            "source_entity": self.source_entity,
            "deprecated": True,
            "replacement_entity": power_entity,
            **self.coordinator.device_attributes(self.source_entity),
        }


class IsolatedPowerSensor(_PowerSensor):
    """Live session-isolated power for one tracked source entity."""

    _unrecorded_attributes = DEVICE_RUNTIME_UNRECORDED_ATTRIBUTES
    _attr_device_class = SensorDeviceClass.POWER
    _attr_state_class = SensorStateClass.MEASUREMENT
    _attr_native_unit_of_measurement = UnitOfPower.WATT
    _attr_suggested_display_precision = 0
    _attr_icon = "mdi:vector-difference"

    def __init__(self, coordinator, source_entity: str) -> None:
        super().__init__(coordinator)
        self.source_entity = source_entity
        key = coordinator.source_registry_key(source_entity)
        self._attr_unique_id = f"{coordinator.entry.entry_id}_{key}_isolated_power"

    @property
    def name(self) -> str:
        """Return a name that follows source-entity renames."""
        return f"{source_display_name(self.coordinator.hass, self.source_entity)} isolated power"

    @property
    def native_value(self) -> float | None:
        return _round(self.coordinator.device_isolated_power_w(self.source_entity), 1)

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        return {"source_entity": self.source_entity, **self.coordinator.device_runtime_attributes(self.source_entity)}


class IsolatedEnergySensor(PowerFingerprintSensor):
    """Cumulative energy integrated only from trustworthy isolated power."""

    _unrecorded_attributes = DEVICE_RUNTIME_UNRECORDED_ATTRIBUTES
    _attr_device_class = SensorDeviceClass.ENERGY
    _attr_state_class = SensorStateClass.TOTAL_INCREASING
    _attr_native_unit_of_measurement = UnitOfEnergy.KILO_WATT_HOUR
    _attr_suggested_display_precision = 3
    _attr_icon = "mdi:lightning-bolt"

    def __init__(self, coordinator, source_entity: str) -> None:
        super().__init__(coordinator)
        self.source_entity = source_entity
        key = coordinator.source_registry_key(source_entity)
        self._attr_unique_id = f"{coordinator.entry.entry_id}_{key}_isolated_energy"

    @property
    def name(self) -> str:
        """Return a name that follows source-entity renames."""
        return f"{source_display_name(self.coordinator.hass, self.source_entity)} isolated energy"

    @property
    def native_value(self) -> float:
        return _round(self.coordinator.device_isolated_energy_kwh(self.source_entity), 3)

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        return {
            "source_entity": self.source_entity,
            "method": "integrated unified live session isolation",
            **self.coordinator.device_runtime_attributes(self.source_entity),
        }


class DeviceEnergySensor(PowerFingerprintSensor):
    """Deprecated cumulative-energy compatibility entity."""

    _attr_entity_registry_enabled_default = False
    _attr_device_class = SensorDeviceClass.ENERGY
    _attr_state_class = SensorStateClass.TOTAL_INCREASING
    _attr_native_unit_of_measurement = UnitOfEnergy.KILO_WATT_HOUR
    _attr_suggested_display_precision = 3

    def __init__(self, coordinator, source_entity: str) -> None:
        super().__init__(coordinator)
        self.source_entity = source_entity
        key = coordinator.source_registry_key(source_entity)
        self._attr_unique_id = f"{coordinator.entry.entry_id}_{key}_estimated_energy"

    @property
    def name(self) -> str:
        """Return a name that follows source-entity renames."""
        return f"{source_display_name(self.coordinator.hass, self.source_entity)} estimated energy"

    @property
    def native_value(self) -> float:
        return _round(self.coordinator.device_energy_kwh(self.source_entity), 3)

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        _power_entity, energy_entity = self.coordinator._canonical_sensor_entity_ids(self.source_entity)
        return {
            "source_entity": self.source_entity,
            "method": "legacy cumulative offset + unified live-isolation energy increments",
            "deprecated": True,
            "replacement_entity": energy_entity,
        }
