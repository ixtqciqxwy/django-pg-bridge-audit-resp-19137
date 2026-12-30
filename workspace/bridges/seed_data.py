"""Deterministic synthetic fixtures, seed 619137.

Generates 16 bridges across 4 districts, 6 span checklists per bridge
(96 rows), 72 findings and a small activity history. Every value is
invented; no real bridge, inspector or municipality data appears anywhere
in the fixtures. Rerunning the seed refreshes the same rows in place.
"""

import random
from decimal import Decimal

from .domain import DISTRICTS, ELEMENTS, RIVERS, SEVERITIES

SEED = 619137
NOTES = [
    "Surface spalling near expansion joint",
    "Corrosion staining on bearing shelf",
    "Hairline crack along girder web",
    "Scour pocket at pier footing",
    "Loose railing post bolts",
    "Blocked drainage scupper",
    "Paint breakdown on cross bracing",
    "Settlement step at approach slab",
    "Vegetation growth at abutment wing wall",
    "Worn anti skid surfacing on approach",
    "Rust weep below deck drainage outlet",
    "Displaced kerb unit near pedestrian refuge",
]

CHECKLIST_STATUSES = ["pending", "done", "flagged"]


def _models():
    from .models import Bridge, Finding, InspectionEvent, SpanChecklist

    return Bridge, Finding, InspectionEvent, SpanChecklist


def _seed_bridges(rng):
    Bridge, _finding, _event, _checklist = _models()
    bridges = []
    for index in range(16):
        bridge, _created = Bridge.objects.update_or_create(
            name=f"Bridge B-{index + 1:02d}",
            defaults={
                "district": DISTRICTS[index % len(DISTRICTS)],
                "river": RIVERS[rng.randrange(len(RIVERS))],
                "built_year": rng.randint(1958, 2019),
                "length_m": Decimal(rng.randint(2400, 38000)) / Decimal(100),
                "condition_score": rng.randint(41, 97),
            },
        )
        bridges.append(bridge)
    return bridges


def _seed_checklists(rng, bridges):
    _bridge, _finding, _event, SpanChecklist = _models()
    checklists = []
    for bridge in bridges:
        for span_no, element in enumerate(ELEMENTS, start=1):
            checklist, _created = SpanChecklist.objects.update_or_create(
                bridge=bridge,
                span_no=span_no,
                defaults={
                    "element": element,
                    "status": rng.choice(CHECKLIST_STATUSES),
                },
            )
            checklists.append(checklist)
    return checklists


def _seed_findings(rng, checklists):
    _bridge, Finding, _event, _checklist = _models()
    if Finding.objects.count() != 0:
        return
    for number in range(72):
        checklist = checklists[rng.randrange(len(checklists))]
        Finding.objects.create(
            bridge=checklist.bridge,
            checklist=checklist,
            severity=SEVERITIES[rng.randrange(len(SEVERITIES))],
            note=NOTES[rng.randrange(len(NOTES))],
            idempotency_key=f"seed-finding-{number:03d}",
        )


def _seed_events(bridges):
    _bridge, _finding, InspectionEvent, _checklist = _models()
    if InspectionEvent.objects.filter(kind="seeded").exists():
        return
    InspectionEvent.objects.create(
        kind="seeded",
        summary="Deterministic register seeded with 16 bridges and 72 findings",
        actor="seed",
    )
    for bridge in bridges[:4]:
        InspectionEvent.objects.create(
            kind="review_opened",
            summary=f"Quarterly review opened for {bridge.name}",
            bridge=bridge,
            actor="seed",
        )


def seed_all():
    """Idempotently populate fixtures; returns (bridges, checklists, findings)."""
    rng = random.Random(SEED)
    bridges = _seed_bridges(rng)
    checklists = _seed_checklists(rng, bridges)
    _seed_findings(rng, checklists)
    _seed_events(bridges)
    Bridge, Finding, _event, SpanChecklist = _models()
    return Bridge.objects.count(), SpanChecklist.objects.count(), Finding.objects.count()
