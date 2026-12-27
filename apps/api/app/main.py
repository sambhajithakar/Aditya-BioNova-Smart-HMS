"""FastAPI application factory: middleware, routers, error handling."""
from __future__ import annotations

import logging
import re
import uuid

from fastapi import Depends, FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.exception_handlers import (
    http_exception_handler,
    request_validation_exception_handler,
)
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy.exc import DBAPIError
from starlette.concurrency import run_in_threadpool
from starlette.exceptions import HTTPException as StarletteHTTPException

from . import __version__
from .config import get_settings
from .entitlements import enforce_writable, require_feature
from .routers import (
    ai,
    ai_agents,
    ai_forecast,
    ai_governance,
    ai_knowledge,
    ai_ocr,
    ai_scribe,
    audit,
    appointments,
    auth,
    billing,
    branches,
    dev,
    devices,
    encounters,
    expenses,
    health,
    inventory,
    ipd,
    lab,
    members,
    opd_queue,
    organization,
    patients,
    pharmacy,
    platform,
    prescriptions,
    reports,
    subscription,
    support,
    saas_billing,
)
from .routers import appointment_slots, checkin, hospital, hospital_docs, ipd_billing, \
    fhir, lab_commercial, pharmacy_billing, portal, \
    printers, reports_advanced, setup

logger = logging.getLogger("hms.api")

BASE_PREFIX = "/api/v1"

# Client-supplied correlation ids are echoed into logs and audit rows
# (varchar(64)); anything else is replaced by a server-generated id.
_REQUEST_ID_RE = re.compile(r"^[A-Za-z0-9._:-]{1,64}$")

# GET endpoints that disclose patient health information. A successful read
# is audited as ``phi.read`` (path only — query strings may hold names or
# phone numbers and are never logged). M8.1 added the Clinical Scribe
# (consultation transcripts and drafts), follow-ups, a patient's message
# history and consents, and the delivery log (who was told what, and when).
_PHI_PATH_RE = re.compile(
    r"^/api/v1/(patients|encounters|prescriptions|lab|ipd|opd|appointments"
    r"|billing/invoices|billing/payments|pharmacy/dispenses|pharmacy/sales"
    r"|pharmacy/reports/schedule-register"
    r"|ai/scribe|ai/ocr|follow-ups|comms/patients|comms/delivery-log|device-readings|fhir)(/|$)"
)
_UUID_RE = re.compile(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}")

# PostgreSQL SQLSTATEs translated into client errors instead of a bare 500.
_PG_ERRORS = {
    "23505": (409, "Conflicts with an existing record"),
    "23P01": (409, "Conflicts with an existing record"),
    "23503": (422, "A referenced record does not exist"),
    "23514": (422, "A value violates a data rule"),
    "23502": (422, "A required value is missing"),
    "22001": (422, "A value is too long"),
    "22003": (422, "A numeric value is out of range"),
    "40001": (409, "Concurrent update; retry the request"),
    "40P01": (409, "Concurrent update; retry the request"),
    # RLS WITH CHECK (e.g. writing into another branch) and revoked DELETE
    "42501": (403, "Not permitted for your branch or role"),
}


def _audit_phi_read(request: Request) -> None:
    from .auditing import record_security_event

    principal = request.state.principal
    path = request.url.path
    ids = _UUID_RE.findall(path)
    record_security_event(
        action="phi.read",
        organization_id=str(principal.organization_id),
        actor_user_id=str(principal.user_id),
        resource_type=_PHI_PATH_RE.match(path).group(1),
        resource_id=ids[-1] if ids else None,
        metadata={"path": path[:300], "role": principal.role_key},
        correlation_id=getattr(request.state, "correlation_id", None),
        ip_address=request.client.host[:60] if request.client else None,
    )


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(
        title=settings.app_name,
        version=__version__,
        description=(
            "Aditya BioNova Smart HMS — multi-tenant clinic & hospital "
            "management API. Synthetic/development data only; no real patient data."
        ),
        openapi_url=f"{BASE_PREFIX}/openapi.json",
        docs_url=f"{BASE_PREFIX}/docs",
        redoc_url=None,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PATCH", "PUT", "DELETE", "OPTIONS"],
        allow_headers=["Authorization", "Content-Type", "X-Request-ID"],
        expose_headers=["X-Request-ID"],
    )

    @app.middleware("http")
    async def request_context(request: Request, call_next):
        rid = request.headers.get("x-request-id") or ""
        if not _REQUEST_ID_RE.match(rid):
            rid = uuid.uuid4().hex
        request.state.correlation_id = rid
        response = await call_next(request)
        if (
            request.method == "GET"
            and 200 <= response.status_code < 300
            and getattr(request.state, "principal", None) is not None
            and _PHI_PATH_RE.match(request.url.path)
        ):
            try:
                await run_in_threadpool(_audit_phi_read, request)
            except Exception:
                # fail closed: no audit trail, no PHI
                logger.exception("phi.read audit failed rid=%s", rid)
                response = JSONResponse(
                    status_code=500,
                    content={"detail": "Internal server error", "correlation_id": rid},
                )
        response.headers["X-Request-ID"] = rid
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "no-referrer"
        response.headers["Cache-Control"] = "no-store"
        return response

    async def _with_correlation(request: Request, response: JSONResponse) -> JSONResponse:
        """Add ``correlation_id`` to FastAPI's standard error bodies (same
        ``detail`` shape as before, so existing clients are unaffected)."""
        import json

        body = json.loads(response.body)
        body["correlation_id"] = getattr(request.state, "correlation_id", "")
        return JSONResponse(status_code=response.status_code, content=body,
                            headers={k: v for k, v in response.headers.items()
                                     if k.lower() not in ("content-length", "content-type")})

    @app.exception_handler(StarletteHTTPException)
    async def http_error(request: Request, exc: StarletteHTTPException) -> JSONResponse:
        return await _with_correlation(request, await http_exception_handler(request, exc))

    @app.exception_handler(RequestValidationError)
    async def validation_error(request: Request, exc: RequestValidationError) -> JSONResponse:
        return await _with_correlation(
            request, await request_validation_exception_handler(request, exc))

    @app.exception_handler(DBAPIError)
    async def db_error(request: Request, exc: DBAPIError) -> JSONResponse:
        rid = getattr(request.state, "correlation_id", "")
        code = getattr(exc.orig, "pgcode", None)
        if code == "P0001":
            # our own trigger guards (immutability, ledgers, state machines):
            # their messages are written for humans and contain no data
            msg = str(getattr(exc.orig, "diag", None) and exc.orig.diag.message_primary
                      or "Operation not allowed")
            return JSONResponse(status_code=409,
                                content={"detail": msg[:300], "correlation_id": rid})
        if code in _PG_ERRORS:
            http_status, msg = _PG_ERRORS[code]
            logger.info("db constraint %s rid=%s path=%s", code, rid, request.url.path)
            return JSONResponse(status_code=http_status,
                                content={"detail": msg, "correlation_id": rid})
        logger.exception("database error rid=%s path=%s", rid, request.url.path)
        return JSONResponse(status_code=500,
                            content={"detail": "Internal server error", "correlation_id": rid})

    @app.exception_handler(Exception)
    async def unhandled(request: Request, exc: Exception) -> JSONResponse:
        rid = getattr(request.state, "correlation_id", "")
        logger.exception("unhandled error rid=%s path=%s", rid, request.url.path)
        return JSONResponse(
            status_code=500,
            content={"detail": "Internal server error", "correlation_id": rid},
        )

    # Account, administration and vendor surfaces stay reachable whatever the
    # subscription state (a lapsed clinic can still manage, export and pay).
    for r in (health.router, auth.router, branches.router, members.router, audit.router,
              organization.router, subscription.router, support.router, platform.router,
              saas_billing.router, saas_billing.webhooks, saas_billing.platform,
              portal.router):  # the portal checks its own feature and tokens
        app.include_router(r, prefix=BASE_PREFIX)

    # Clinical/operational modules: gated by the edition's features; writes
    # need a writable subscription (reads always work — records stay accessible).
    app.include_router(patients.router, prefix=BASE_PREFIX,
                       dependencies=[Depends(enforce_writable)])
    # Smart Setup / printers: configuration reads always work, writes need a
    # writable subscription
    for r in (setup.router, printers.router):
        app.include_router(r, prefix=BASE_PREFIX, dependencies=[Depends(enforce_writable)])
    gated = [
        # slots BEFORE appointments: /appointments/slots vs /appointments/{id}
        (appointment_slots.router, "appointments"), (checkin.router, "opd_queue"),
        (appointments.router, "appointments"), (opd_queue.router, "opd_queue"),
        (encounters.router, "consultation"), (prescriptions.router, "consultation"),
        (billing.router, "billing"), (pharmacy.router, "pharmacy"),
        (pharmacy_billing.router, "pharmacy"),
        (lab.router, "laboratory"), (lab_commercial.router, "laboratory"),
        (ipd.router, "ipd"), (ipd_billing.router, "ipd"),
        (hospital.er_router, "emergency"), (hospital.ot_router, "ot"),
        (hospital.nursing_router, "nursing"),
        (hospital_docs.docs_router, "consultation"), (hospital_docs.tpa_router, "insurance_tpa"),
        (hospital_docs.amb_router, "emergency"), (hospital_docs.icu_router, "nursing"),
        (inventory.router, "inventory"),
        (expenses.router, "expenses"), (reports.router, "reports_basic"),
        (reports_advanced.router, "reports_advanced"),
        (reports_advanced.display_router, "opd_queue"),
        (devices.router, "medical_devices"), (fhir.router, "fhir_api"),
    ]
    for r, feature in gated:
        app.include_router(r, prefix=BASE_PREFIX,
                           dependencies=[Depends(require_feature(feature))])
    # AI: questions are reads, so they keep working on a read-only subscription
    app.include_router(ai.router, prefix=BASE_PREFIX, dependencies=[
        Depends(require_feature("ai_copilot", writes_need_writable=False))])
    # Communications v2 + follow-up CRM: channels are gated per message
    # (comms_email/sms/whatsapp) inside the router; follow-ups ride on appointments.
    from .routers import comms, follow_ups
    app.include_router(comms.router, prefix=BASE_PREFIX, dependencies=[Depends(enforce_writable)])
    app.include_router(follow_ups.router, prefix=BASE_PREFIX,
                       dependencies=[Depends(require_feature("appointments"))])
    # AI-1 (docs/AI_ARCHITECTURE.md §3, §5-§7): each module behind its own edition feature
    app.include_router(ai_governance.router, prefix=BASE_PREFIX, dependencies=[
        Depends(require_feature("ai_copilot", writes_need_writable=False))])
    app.include_router(ai_forecast.router, prefix=BASE_PREFIX,
                       dependencies=[Depends(require_feature("ai_forecast"))])
    app.include_router(ai_knowledge.router, prefix=BASE_PREFIX,
                       dependencies=[Depends(require_feature("ai_rag"))])
    app.include_router(ai_agents.router, prefix=BASE_PREFIX,
                       dependencies=[Depends(require_feature("ai_agents"))])
    app.include_router(ai_scribe.router, prefix=BASE_PREFIX,
                       dependencies=[Depends(require_feature("ai_scribe"))])
    app.include_router(ai_ocr.router, prefix=BASE_PREFIX,
                       dependencies=[Depends(require_feature("ai_document"))])
    if settings.is_dev:
        app.include_router(dev.router, prefix=BASE_PREFIX)
    return app


app = create_app()
