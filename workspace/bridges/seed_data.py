"""Deterministic synthetic fixtures, seed 619137.

Generates 16 bridges across 4 districts, 6 span checklists per bridge
(96 rows) and 72 findings. Every value is invented; no real bridge,
inspector or municipality data appears anywhere in the fixtures.
"""
import random
from decimal import Decimal

from .models import Bridge, Finding, SpanChecklist

SEED = 619137
DISTRICTS = ["Northbank", "Eastvale", "Southmere", "Westford"]
RIVERS = ["River Alder", "River Bex", "River Corin", "River Dace", "River Esk", "River Fenn"]
ELEMENTS = ["deck", "girder", "bearing", "pier", "abutment", "railing"]
SEVERITIES = ["low", "medium", "high", "critical"]
NOTES = [
    "Surface spalling near expansion joint",
    "Corrosion staining on bearing shelf",
    "Hairline crack along girder web",
    "Scour pocket at pier footing",
    "Loose railing post bolts",
    "Blocked drainage scupper",
    "Paint breakdown on cross bracing",
    "Settlement step at approach slab",
]


def seed_all():
    """Idempotently populate fixtures; returns (bridges, checklists, findings)."""
    rng = random.Random(SEED)
    bridges = []
    for index in range(16):
        bridge, _ = Bridge.objects.update_or_create(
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

    checklists = []
    for bridge in bridges:
        for span_no, element in enumerate(ELEMENTS, start=1):
            checklist, _ = SpanChecklist.objects.update_or_create(
                bridge=bridge,
                span_no=span_no,
                defaults={"element": element, "status": rng.choice(["pending", "done", "flagged"])},
            )
            checklists.append(checklist)

    if Finding.objects.count() == 0:
        for number in range(72):
            checklist = checklists[rng.randrange(len(checklists))]
            Finding.objects.create(
                bridge=checklist.bridge,
                checklist=checklist,
                severity=SEVERITIES[rng.randrange(len(SEVERITIES))],
                note=NOTES[rng.randrange(len(NOTES))],
                idempotency_key=f"seed-finding-{number:03d}",
            )

    return Bridge.objects.count(), SpanChecklist.objects.count(), Finding.objects.count()
