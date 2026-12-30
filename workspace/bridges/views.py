"""HTTP views for the bridge audit portal.

The review page and the bridge list serve the desktop review flow, the
detail endpoints expose checklists and findings, and the reporting
endpoints answer district, element, backlog, risk, schedule, quality,
search, digest, export and activity questions from the same register.
"""

import json

from django.db.models import Count
from django.http import HttpResponse, JsonResponse
from django.shortcuts import render
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_GET, require_POST

from . import apps, context, middleware, seed_data, urls
from .analytics import condition_band, risk_score
from .audit_log import event_history, record_event
from .domain import catalogue_payload
from .exports import build_export
from .health import readiness_payload
from .importers import import_summary, validate_import_batch
from .models import Bridge, Finding, SpanChecklist
from .notifications import build_digest
from .pagination import parse_page_window, slice_page
from .preferences import (
    apply_preferences,
    preferences_from_payload,
    preferences_from_request,
)
from .quality import quality_report
from .queries import bridge_detail_queryset, bridges_with_finding_counts
from .reporting import (
    district_report,
    element_report,
    programme_overview,
    renewal_candidates,
    severity_backlog,
)
from .risk import queue_summary, risk_queue
from .scheduling import schedule_rows
from .search import search_bridges
from .serializers import bridge_detail_payload, bridge_summary_payload
from .services import record_finding, set_checklist_status
from .validation import (
    ParameterError,
    clean_text,
    parse_district,
    parse_export_format,
    parse_severity,
    parse_sort,
    parse_year_range,
)

SEVERITIES = {"low", "medium", "high", "critical"}


def _parameter_error(error):
    return JsonResponse({"errors": error.errors}, status=422)


@require_GET
def audit_page(request):
    bridges = Bridge.objects.annotate(open_findings=Count("findings")).order_by("id")
    district = request.GET.get("district", "")
    if district:
        bridges = bridges.filter(district=district)
    findings = Finding.objects.select_related("bridge").order_by("id")[:72]
    overview = programme_overview()
    return render(
        request,
        "audit.html",
        {
            "bridges": bridges,
            "findings": findings,
            "district": district,
            "q": request.GET.get("q", ""),
            "overview": overview,
            "urgent_queue": risk_queue(limit=5),
            "district_rows": district_report(),
        },
    )


@require_GET
def api_bridges(request):
    bridges = Bridge.objects.annotate(open_findings=Count("findings")).order_by("id")
    district = request.GET.get("district", "")
    if district:
        bridges = bridges.filter(district=district)
    results = [
        {
            "id": bridge.id,
            "name": bridge.name,
            "district": bridge.district,
            "river": bridge.river,
            "condition_score": bridge.condition_score,
            "open_findings": bridge.open_findings,
        }
        for bridge in bridges
    ]
    return JsonResponse({"count": len(results), "results": results})


@csrf_exempt
@require_POST
def api_findings(request):
    try:
        payload = json.loads(request.body.decode("utf-8") or "{}")
    except (ValueError, UnicodeDecodeError):
        return JsonResponse({"error": "invalid json"}, status=400)
    if not isinstance(payload, dict):
        return JsonResponse({"error": "invalid finding"}, status=400)

    bridge_id = payload.get("bridge_id")
    severity = payload.get("severity")
    raw_note = payload.get("note")
    note = raw_note.strip() if isinstance(raw_note, str) else ""
    bridge = None
    if isinstance(bridge_id, int) and not isinstance(bridge_id, bool):
        bridge = Bridge.objects.filter(id=bridge_id).first()
    if severity not in SEVERITIES or not note or bridge is None:
        return JsonResponse({"error": "invalid finding"}, status=400)

    finding = record_finding(bridge, severity, note)
    return JsonResponse({"id": finding.id, "duplicate": False}, status=201)


def _bridge_detail_payload(bridge):
    findings = list(bridge.findings.order_by("id"))
    critical = sum(1 for finding in findings if finding.severity == "critical")
    high = sum(1 for finding in findings if finding.severity == "high")
    return {
        "id": bridge.id,
        "name": bridge.name,
        "district": bridge.district,
        "river": bridge.river,
        "built_year": bridge.built_year,
        "length_m": str(bridge.length_m),
        "condition_score": bridge.condition_score,
        "condition_band": condition_band(bridge.condition_score),
        "open_findings": len(findings),
        "risk_score": risk_score(bridge, critical, high),
        "checklists": [
            {
                "id": item.id,
                "span_no": item.span_no,
                "element": item.element,
                "status": item.status,
            }
            for item in bridge.checklists.order_by("span_no")
        ],
        "findings": [
            {
                "id": finding.id,
                "severity": finding.severity,
                "note": finding.note,
                "checklist_id": finding.checklist_id,
            }
            for finding in findings
        ],
    }


@require_GET
def api_bridge_detail(request, bridge_id):
    bridge = bridge_detail_queryset().filter(id=bridge_id).first()
    if bridge is None:
        return JsonResponse({"errors": {"bridge_id": "unknown bridge"}}, status=404)
    checklists = list(bridge.checklists.all())
    findings = list(bridge.findings.all())
    return JsonResponse(bridge_detail_payload(bridge, checklists, findings))


@require_GET
def bridge_detail_page(request, bridge_id):
    bridge = Bridge.objects.filter(id=bridge_id).first()
    if bridge is None:
        return JsonResponse({"errors": {"bridge_id": "unknown bridge"}}, status=404)
    payload = _bridge_detail_payload(bridge)
    return render(
        request,
        "bridge_detail.html",
        {
            "bridge": bridge,
            "condition_band": payload["condition_band"],
            "open_findings": payload["open_findings"],
            "risk_score": payload["risk_score"],
            "checklists": bridge.checklists.order_by("span_no"),
            "findings": bridge.findings.order_by("id"),
        },
    )


@require_GET
def healthz(request):
    payload = readiness_payload()
    return JsonResponse(payload, status=200 if payload["ready"] else 503)


@require_GET
def api_catalogue(request):
    return JsonResponse(catalogue_payload())


@require_GET
def api_overview(request):
    return JsonResponse(programme_overview())


@require_GET
def api_district_report(request):
    return JsonResponse({"results": district_report()})


@require_GET
def api_element_report(request):
    return JsonResponse({"results": element_report()})


@require_GET
def api_backlog(request):
    return JsonResponse(severity_backlog())


@require_GET
def api_risk_queue(request):
    try:
        district = parse_district(request.GET)
    except ParameterError as error:
        return _parameter_error(error)
    window = parse_page_window(request.GET, default_size=16)
    rows = risk_queue(limit=window.page_size, district=district)
    return JsonResponse(
        {"count": len(rows), "summary": queue_summary(rows), "results": rows}
    )


@require_GET
def api_schedule(request):
    try:
        district = parse_district(request.GET)
    except ParameterError as error:
        return _parameter_error(error)
    bridges = bridges_with_finding_counts()
    if district:
        bridges = bridges.filter(district=district)
    rows = schedule_rows(list(bridges))
    window = parse_page_window(request.GET, default_size=16)
    chunk, meta = slice_page(rows, window)
    return JsonResponse({"pagination": meta, "results": chunk})


@require_GET
def api_renewal(request):
    try:
        built_from, built_to = parse_year_range(request.GET)
        sort = parse_sort(request.GET, default="condition_score")
    except ParameterError as error:
        return _parameter_error(error)
    rows = renewal_candidates(built_from=built_from, built_to=built_to, limit=16)
    payload = [bridge_summary_payload(bridge) for bridge in rows]
    return JsonResponse({"sort": sort, "count": len(payload), "results": payload})


@require_GET
def api_quality(request):
    return JsonResponse(quality_report())


@require_GET
def api_search(request):
    query = clean_text(request.GET.get("q", ""), limit=80)
    return JsonResponse(search_bridges(query))


@require_GET
def api_digest(request):
    return JsonResponse(build_digest())


@require_GET
def api_events(request):
    kind = clean_text(request.GET.get("kind", ""), limit=40)
    window = parse_page_window(request.GET, default_size=50)
    return JsonResponse(event_history(limit=window.page_size, kind=kind))


@require_GET
def api_export(request):
    try:
        district = parse_district(request.GET)
        severity = parse_severity(request.GET)
        fmt = parse_export_format(request.GET)
    except ParameterError as error:
        return _parameter_error(error)
    kind = clean_text(request.GET.get("kind", "bridges"), limit=20)
    if kind not in ("bridges", "findings"):
        return JsonResponse(
            {"errors": {"kind": "kind must be bridges or findings"}}, status=422
        )
    bridges = bridges_with_finding_counts()
    findings = Finding.objects.select_related("bridge", "checklist").order_by("id")
    if district:
        bridges = bridges.filter(district=district)
        findings = findings.filter(bridge__district=district)
    if severity:
        findings = findings.filter(severity=severity)
    filename, content_type, body = build_export(
        kind, list(bridges), list(findings), district=district, fmt=fmt
    )
    record_event("report_exported", f"exported {filename}")
    response = HttpResponse(body, content_type=content_type)
    response["Content-Disposition"] = f'attachment; filename="{filename}"'
    return response


@csrf_exempt
@require_POST
def api_import_validate(request):
    try:
        payload = json.loads(request.body.decode("utf-8") or "{}")
    except (ValueError, UnicodeDecodeError):
        return JsonResponse(
            {"errors": {"body": "request body must be JSON"}}, status=422
        )
    rows = payload.get("rows") if isinstance(payload, dict) else None
    result = validate_import_batch(rows)
    record_event("import_validated", import_summary(result))
    status = 200 if result["rejected"] == 0 else 422
    return JsonResponse(result, status=status)


@csrf_exempt
def api_preferences(request):
    if request.method == "GET":
        return JsonResponse(preferences_from_request(request).as_dict())
    if request.method != "POST":
        return JsonResponse({"errors": {"method": "GET or POST only"}}, status=405)
    try:
        payload = json.loads(request.body.decode("utf-8") or "{}")
    except (ValueError, UnicodeDecodeError):
        return JsonResponse(
            {"errors": {"body": "request body must be JSON"}}, status=422
        )
    preferences = preferences_from_payload(payload)
    response = JsonResponse(preferences.as_dict())
    return apply_preferences(response, preferences)


@csrf_exempt
@require_POST
def api_checklist_status(request, checklist_id):
    checklist = (
        SpanChecklist.objects.select_related("bridge").filter(id=checklist_id).first()
    )
    if checklist is None:
        return JsonResponse(
            {"errors": {"checklist_id": "unknown checklist"}}, status=404
        )
    try:
        payload = json.loads(request.body.decode("utf-8") or "{}")
    except (ValueError, UnicodeDecodeError):
        return JsonResponse(
            {"errors": {"body": "request body must be JSON"}}, status=422
        )
    status = payload.get("status") if isinstance(payload, dict) else None
    if status not in ("pending", "done", "flagged"):
        return JsonResponse(
            {"errors": {"status": "status must be pending, done or flagged"}},
            status=422,
        )
    updated = set_checklist_status(checklist, status)
    return JsonResponse(
        {"id": updated.id, "bridge_id": updated.bridge_id, "status": updated.status}
    )


def runtime_modules(request=None):
    """Runtime modules wired through the portal entry points."""
    assert apps.BridgesConfig.name == "bridges"
    assert callable(context.portal_context)
    assert middleware.HEADER_REQUEST_ID == "X-Request-Id"
    if request is not None:
        middleware.request_id_of(request)
    assert seed_data.SEED == 619137
    assert urls.urlpatterns
    return apps, context, middleware, seed_data, urls
