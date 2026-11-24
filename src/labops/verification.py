import re
from zoneinfo import ZoneInfo
from sqlalchemy import select
from .database import Asset, Document, Reservation
from .schemas import BorrowInput, LabConfig


def asset_view(asset):
    return {"id": asset.id, "unit_id": asset.unit_id, "name": asset.name, "model": asset.model,
        "category": asset.category, "status": asset.status, "capabilities": asset.capabilities}


def available_assets(session, lab_id, payload, excluded=None):
    excluded = set(excluded or [])
    occupied = set(session.scalars(select(Reservation.asset_id).join(Asset, Asset.id == Reservation.asset_id).where(
        Asset.lab_id == lab_id, Reservation.active.is_(True), Reservation.starts_at < payload.ends_at,
        Reservation.ends_at > payload.starts_at)))
    return [asset for asset in session.scalars(select(Asset).where(Asset.lab_id == lab_id).order_by(Asset.id))
        if asset.status == "available" and asset.id not in occupied and asset.id not in excluded]


def allocate(session, lab_id, payload, excluded=None):
    candidates = available_assets(session, lab_id, payload, excluded)
    selected, shortages = [], []
    for need in payload.items:
        matches = [a for a in candidates if a.category == need.category and a.id not in selected]
        selected.extend(a.id for a in matches[:need.quantity])
        if len(matches) < need.quantity:
            shortages.append({"code": "insufficient_inventory", "message": f"Only {len(matches)} suitable {need.category} unit(s) are available; {need.quantity} requested.", "severity": "block"})
    return selected, shortages


def verify(session, lab, payload, asset_ids):
    config = LabConfig.model_validate(lab.config)
    issues, citations, excluded = [], [], []
    def issue(code, message, severity="clarify", source_id=None):
        issues.append({"code": code, "message": message, "severity": severity, "source_id": source_id})
    duration = (payload.ends_at - payload.starts_at).total_seconds() / 3600
    if duration > config.max_duration_hours:
        issue("duration_limit", f"This lab permits loans of at most {config.max_duration_hours} hours.", "block")
    local_start, local_end = payload.starts_at.astimezone(ZoneInfo(config.timezone)), payload.ends_at.astimezone(ZoneInfo(config.timezone))
    if config.overnight_requires_faculty and local_start.date() != local_end.date() and not payload.faculty_approved:
        issue("faculty_approval", "Confirm faculty approval for an overnight loan.")
    if payload.environment == "unknown":
        issue("event_environment", "Will the equipment be used indoors or outdoors?")
    if payload.environment == "outdoor" and config.outdoor_requires_weather_confirmation and payload.weather == "unknown":
        issue("weather_confirmation", "Confirm whether the outdoor setup will remain dry and sheltered.")
    if not payload.items:
        issue("equipment_needed", "Specify the equipment category and quantity.")
    for need in payload.items:
        if need.category not in config.categories:
            issue("unsupported_category", "This lab does not provide " + need.category + ".", "block")
        required = config.training_required.get(need.category)
        if required and required not in payload.training:
            issue("training_required", "Confirm completed training: " + required + ".")
    documents = list(session.scalars(select(Document).where(Document.lab_id == lab.id, Document.active.is_(True))))
    for document in documents:
        for rule in document.rules:
            if rule.get("model") is None and rule["kind"] in {"max_duration_hours", "overnight_requires_faculty", "outdoor_dry_only", "manager_approval", "maintenance_excluded", "training_required"}:
                quote = rule.get("quote", "")
                if not quote or quote not in document.content:
                    issue("unsupported_evidence", "A policy condition has no supporting source passage.", source_id=document.id)
                    continue
                citations.append({"document_id": document.id, "source": document.name, "version": document.version,
                    "page": rule.get("page", 1), "quote": quote})
                if rule["kind"] == "overnight_requires_faculty" and not config.overnight_requires_faculty:
                    issue("config_document_conflict", "The source requires overnight faculty approval, but the lab configuration does not.", source_id=document.id)
                if rule["kind"] == "training_required" and config.training_required.get(rule.get("category")) != rule["value"]:
                    issue("config_document_conflict", "The source training requirement differs from the lab configuration. Staff must reconcile them.", source_id=document.id)
                if rule["kind"] == "outdoor_dry_only" and payload.environment == "outdoor":
                    if payload.weather == "wet":
                        issue("policy_dry_only", "The lab policy requires a dry, sheltered outdoor setup.", "block", document.id)
                    elif payload.weather == "unknown":
                        issue("weather_confirmation", "Confirm a dry, sheltered outdoor setup as required by the source policy.", source_id=document.id)
            if rule.get("model") is None and rule["kind"] == "max_duration_hours" and rule["value"] < config.max_duration_hours:
                issue("config_document_conflict", "The source policy states a stricter duration limit than the lab configuration. Staff must reconcile them.", source_id=document.id)
            if rule.get("model") is None and rule["kind"] == "needs_review":
                issue("policy_needs_review", "A policy condition needs staff interpretation: " + rule["quote"], source_id=document.id)
    for document in documents:
        if not document.rules:
            for paragraph in document.content.split("\n\n"):
                if any(word in paragraph.lower() for word in ["overnight", "approval", "hours"]):
                    citations.append({"document_id": document.id, "source": document.name, "version": document.version, "page": 1, "quote": paragraph})
    for asset_id in asset_ids:
        asset = session.get(Asset, asset_id)
        if not asset or asset.lab_id != lab.id:
            issue("invalid_asset", "Proposed equipment does not belong to this lab.", "block")
            continue
        if asset.status != "available":
            issue("asset_unavailable", asset.name + " is not available.", "block")
        manuals = [doc for doc in documents if re.search(r"Equipment model:\s*" + re.escape(asset.model) + r"\s*(?:\n|$)", doc.content, re.I) or any(r.get("model") == asset.model for r in doc.rules)]
        if asset.capabilities.get("manual_required") and not manuals:
            issue("missing_manual", "A source manual is required to verify " + asset.model + ".")
        rules = [(doc, rule) for doc in manuals for rule in doc.rules if rule.get("model") == asset.model]
        conflicting_outdoor = {rule["kind"] for _, rule in rules}.issuperset({"outdoor_prohibited", "outdoor_allowed"})
        if conflicting_outdoor and payload.environment == "outdoor":
            issue("document_conflict", "Active manuals disagree about outdoor use of " + asset.model + ". Staff clarification is needed.")
        for doc, rule in rules:
            quote = rule.get("quote", "")
            if not quote or quote not in doc.content:
                issue("unsupported_evidence", "A compatibility claim has no supporting source passage.")
                continue
            citation = {"document_id": doc.id, "source": doc.name, "version": doc.version, "page": rule.get("page", 1), "quote": quote}
            if citation not in citations:
                citations.append(citation)
            reason = None
            if rule["kind"] == "phantom_power":
                if payload.phantom_power == "unavailable":
                    reason = asset.model + " requires 48 V phantom power, which is unavailable."
                elif payload.phantom_power == "unknown":
                    issue("phantom_power_unknown", "Confirm a compatible 48 V phantom-power input for " + asset.model + ".", source_id=doc.id)
            elif rule["kind"] == "outdoor_prohibited" and payload.environment == "outdoor" and not conflicting_outdoor:
                reason = asset.model + " has an explicit outdoor-use restriction."
            elif rule["kind"] == "dry_only" and payload.environment == "outdoor" and payload.weather == "wet":
                reason = asset.model + " must remain dry; the described event is wet."
            elif rule["kind"] == "needs_review":
                issue("manual_needs_review", asset.model + " has a condition needing staff interpretation: " + quote, source_id=doc.id)
            if reason:
                # A cited model-level restriction applies to every unit of that model.
                # Avoid spending one retry per identical unsuitable physical unit.
                excluded.extend(session.scalars(select(Asset.id).where(Asset.lab_id == lab.id, Asset.model == asset.model)))
                issue("incompatible_equipment", reason, "replan", doc.id)
    return {"issues": issues, "citations": citations, "excluded": sorted(set(excluded))}
