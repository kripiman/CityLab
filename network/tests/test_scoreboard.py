"""
Tests unitarios para network/scoreboard.py (Fase 4 - Métricas SOC MTTD/MTTR)
"""

import json
import pytest
from network.scoreboard import ScoreboardEngine, parse_iso_or_epoch


def test_parse_iso_or_epoch():
    """Verifica la conversión de timestamps variados a float epoch."""
    # Epoch float
    assert parse_iso_or_epoch(1700000000.5) == 1700000000.5
    # Numeric string
    assert parse_iso_or_epoch("1700000000.0") == 1700000000.0
    # ISO 8601 UTC
    ts_iso = "2026-08-28T12:00:00Z"
    epoch = parse_iso_or_epoch(ts_iso)
    assert epoch is not None
    assert epoch > 1700000000
    # None
    assert parse_iso_or_epoch(None) is None


def test_scoreboard_empty_events():
    """Verifica que un buffer vacío no cause excepciones y reporte métricas vacías."""
    engine = ScoreboardEngine()
    scorecard = engine.generate_scorecard(scenario_id="01", events=[])

    assert scorecard["scenario_id"] == "01"
    assert scorecard["total_events_analyzed"] == 0
    metrics = scorecard["soc_metrics"]
    assert metrics["mttd_seconds"] is None
    assert metrics["mttr_seconds"] is None
    assert metrics["attacks_detected"] == 0
    assert metrics["alerts_generated"] == 0


def test_soc_metrics_mttd_mttr_exact():
    """Calcula MTTD y MTTR exactos a partir de eventos sintéticos con timestamps conocidos."""
    engine = ScoreboardEngine()

    t0 = 1756400000.0  # Attack begins
    t_alert = t0 + 4.25  # SIEM Alert 4.25s later
    t_defense = t_alert + 2.5  # SDN Circuit Breaker mitigation 2.5s after alert

    synthetic_events = [
        {
            "timestamp": t0,
            "event_category": "honeypot",
            "event_type": "intrusion",
            "severity": "MEDIUM",
            "source_ip": "10.0.1.10",
            "destination_ip": "10.0.5.99",
            "service_name": "modbus_honeypot",
            "message": "Ataque Modbus write detectado sobre honeypot",
        },
        {
            "timestamp": t_alert,
            "event_category": "alert",
            "event_type": "alert",
            "severity": "CRITICAL",
            "source_ip": "10.0.2.20",
            "destination_ip": "10.0.2.20",
            "service_name": "siem_pipeline",
            "message": "SIEM Correlated Alert: Industroyer2 GOOSE Spoofing detected",
        },
        {
            "timestamp": t_defense,
            "event_category": "defense",
            "event_type": "mitigation",
            "severity": "HIGH",
            "source_ip": "10.0.2.20",
            "destination_ip": "10.0.3.20",
            "service_name": "sdn_controller",
            "message": "SDN circuit_breaker triggered: isolating compromised host s3",
        },
    ]

    metrics = engine.compute_soc_metrics(synthetic_events)

    assert metrics.total_events == 3
    assert metrics.attack_events_count == 1
    assert metrics.alert_events_count == 1
    assert metrics.defense_events_count == 1

    assert metrics.mttd_seconds == 4.25
    assert metrics.mttr_seconds == 2.5

    scorecard = engine.generate_scorecard(scenario_id="02", events=synthetic_events)
    assert scorecard["soc_metrics"]["mttd_formatted"] == "4.250s"
    assert scorecard["soc_metrics"]["mttr_formatted"] == "2.500s"


def test_parse_iso_milliseconds():
    assert parse_iso_or_epoch("2026-08-28T12:00:00.250Z") == parse_iso_or_epoch("2026-08-28T12:00:00Z") + 0.25


def test_fetch_siem_events_unwraps_envelope(monkeypatch):
    """/api/siem/events devuelve {'events': [...], 'count': N}; fetch debe entregar la lista."""
    import io
    import urllib.request

    payload = json.dumps({"events": [{"timestamp": "2026-08-28T12:00:00Z"}], "count": 1}).encode()
    monkeypatch.setattr(urllib.request, "urlopen", lambda *a, **k: io.BytesIO(payload))
    assert ScoreboardEngine(siem_url="http://x").fetch_siem_events() == [{"timestamp": "2026-08-28T12:00:00Z"}]


def test_soc_metrics_with_correlated_alerts():
    engine = ScoreboardEngine()
    events = [
        {
            "timestamp": "2026-08-28T12:00:00.000Z",
            "event_category": "honeypot",
            "event_type": "alert",
            "severity": "HIGH",
            "source_ip": "10.0.1.10",
            "destination_ip": "10.0.5.99",
            "service_name": "modbus_honeypot",
            "message": "Escaneo honeypot OT",
        },
        {
            "timestamp": "2026-08-28T12:00:00.002Z",
            "event_category": "process_control",
            "event_type": "alert",
            "severity": "CRITICAL",
            "source_ip": "10.0.1.10",
            "destination_ip": "10.0.3.20",
            "service_name": "modbus_dpi",
            "message": "Escritura Modbus no autorizada",
        },
    ]
    alerts = [
        {
            "alert_id": "SOC-ALT-0001",
            "name": "Ataque Ciberfísico en Cascada Detectado",
            "severity": "CRITICAL",
            "timestamp": "2026-08-28T12:00:00.010Z",
        }
    ]
    scorecard = engine.generate_scorecard(scenario_id="05", events=events, alerts=alerts)
    metrics = scorecard["soc_metrics"]
    assert metrics["mttd_seconds"] == 0.01
    assert metrics["mttd_formatted"] == "0.010s"
    assert metrics["attacks_detected"] >= 1
    assert metrics["alerts_generated"] == 1


def test_soc_metrics_without_correlated_alerts_mttd_none():
    engine = ScoreboardEngine()
    events = [
        {
            "timestamp": "2026-08-28T12:00:00.000Z",
            "event_category": "honeypot",
            "event_type": "alert",
            "severity": "HIGH",
            "source_ip": "10.0.1.10",
            "destination_ip": "10.0.5.99",
            "service_name": "modbus_honeypot",
            "message": "Escaneo honeypot OT",
        },
        {
            "timestamp": "2026-08-28T12:00:00.002Z",
            "event_category": "process_control",
            "event_type": "alert",
            "severity": "CRITICAL",
            "source_ip": "10.0.1.10",
            "destination_ip": "10.0.3.20",
            "service_name": "modbus_dpi",
            "message": "Escritura Modbus no autorizada",
        },
    ]
    metrics = engine.compute_soc_metrics(events, alerts=[])
    assert metrics.mttd_seconds is None
    assert metrics.alert_events_count == 0
    assert metrics.attack_events_count >= 1


def test_fetch_siem_alerts_unwraps_envelope(monkeypatch):
    import io
    import urllib.request

    payload = json.dumps({"active_alerts": [{"timestamp": "2026-08-28T12:00:00.010Z"}], "count": 1}).encode()
    monkeypatch.setattr(urllib.request, "urlopen", lambda *a, **k: io.BytesIO(payload))
    assert ScoreboardEngine(siem_url="http://x").fetch_siem_alerts() == [{"timestamp": "2026-08-28T12:00:00.010Z"}]
