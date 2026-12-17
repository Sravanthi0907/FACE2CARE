"""
Public QR Emergency Card API (Section 9.8, Section 6, Section 12).
Blueprint prefix: /api/v1/public
"""
import json
import logging
from flask import Blueprint, request

from app.db import (
    entries as entry_repo,
    patients as pat_repo,
    users as user_repo,
    audit
)
from app.security.permissions import api_success, api_error
from app.security.ratelimit import check_ip_rate

bp = Blueprint("api_public", __name__, url_prefix="/api/v1/public")
logger = logging.getLogger(__name__)


@bp.route("/card/<token>", methods=["GET"])
def get_public_card_data(token: str):
    """
    Public emergency health card data endpoint.
    No authentication required. Rate-limited by IP.

    Returns EXACTLY 4 fields:
    1. name
    2. blood_group
    3. allergies
    4. emergency_contact

    Refuses invalid, expired, or disabled tokens.
    """
    ip = request.remote_addr
    if not check_ip_rate(ip):
        return api_error("RATE_LIMITED", "Too many requests. Please wait.", 429)

    card = entry_repo.get_public_card_by_token(token)
    if not card or not card["enabled"]:
        return api_error("NOT_FOUND", "Emergency card not found or disabled by patient.", 404)

    patient_id = card["patient_id"]
    profile = pat_repo.get_profile(patient_id)
    user = user_repo.get_by_id(patient_id)
    if not profile or not user or user["status"] != "approved":
        return api_error("NOT_FOUND", "Emergency card not found.", 404)

    allergies = json.loads(profile["allergies_json"] or "[]")
    contacts = json.loads(profile["emergency_contacts_json"] or "[]")
    primary_contact = contacts[0] if contacts else None

    audit.log(
        action="PUBLIC_QR_VIEW",
        patient_id=patient_id,
        reason="Anonymous scan of public QR emergency health card",
        method="system",
        details={"token_prefix": token[:8]},
        ip=ip
    )

    # EXACTLY 4 fields returned — NO OTHER FIELDS
    return api_success({
        "name": user["full_name"],
        "blood_group": profile["blood_group"] or "Unknown",
        "allergies": allergies,
        "emergency_contact": primary_contact
    })
