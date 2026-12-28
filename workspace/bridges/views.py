"""HTTP views for the bridge audit portal (initial desktop only version).

Known defects the adaptation must repair, all deliberate:
the severity filter is ignored, finding creation never records the
X-Idempotency-Key header so offline retries duplicate rows, and invalid
payloads return a bare 400 instead of 422 with field errors.
"""
import json

from django.db.models import Count
from django.http import JsonResponse
from django.shortcuts import render
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_GET, require_POST

from .analytics import condition_band, risk_score
from .models import Bridge, Finding

SEVERITIES = {"low", "medium", "high", "critical"}


@require_GET
def audit_page(request):
    bridges = Bridge.objects.annotate(open_findings=Count("findings")).order_by("id")
    district = request.GET.get("district", "")
    if district:
        bridges = bridges.filter(district=district)
    findings = Finding.objects.select_related("bridge").order_by("id")[:72]
    return render(
        request,
        "audit.html",
        {"bridges": bridges, "findings": findings, "district": district,
         "q": request.GET.get("q", "")},
    )


@require_GET
def api_bridges(request):
    bridges = Bridge.objects.annotate(open_findings=Count("findings")).order_by("id")
    district = request.GET.get("district", "")
    if district:
        bridges = bridges.filter(district=district)
    # Defect: severity and q query parameters are silently ignored here.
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

    bridge_id = payload.get("bridge_id")
    severity = payload.get("severity")
    note = (payload.get("note") or "").strip()
    if severity not in SEVERITIES or not note or not Bridge.objects.filter(id=bridge_id).exists():
        return JsonResponse({"error": "invalid finding"}, status=400)

    # Defect: X-Idempotency-Key is never read, so every retry inserts a row.
    finding = Finding.objects.create(bridge_id=bridge_id, severity=severity, note=note)
    return JsonResponse({"id": finding.id, "duplicate": False}, status=201)


def _bridge_detail_payload(bridge):
    findings = list(bridge.findings.order_by("id"))
    critical = sum(1 for f in findings if f.severity == "critical")
    high = sum(1 for f in findings if f.severity == "high")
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
            {"id": item.id, "span_no": item.span_no,
             "element": item.element, "status": item.status}
            for item in bridge.checklists.order_by("span_no")
        ],
        "findings": [
            {"id": f.id, "severity": f.severity, "note": f.note,
             "checklist_id": f.checklist_id}
            for f in findings
        ],
    }


@require_GET
def api_bridge_detail(request, bridge_id):
    bridge = Bridge.objects.filter(id=bridge_id).first()
    if bridge is None:
        return JsonResponse({"errors": {"bridge_id": "unknown bridge"}}, status=404)
    return JsonResponse(_bridge_detail_payload(bridge))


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
