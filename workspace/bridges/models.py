"""Domain models for the municipal bridge inspection portal.

A Bridge owns six SpanChecklist rows, one per inspected element group,
and any number of Finding rows recorded by field inspectors. Finding
carries a nullable unique client key column so the database itself can
guarantee that a retried sync stores exactly one row. InspectionEvent
records programme activity such as exports and import checks.
"""

from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models

from . import apps, context, middleware, seed_data, urls
from .domain import CHECKLIST_STATUSES, ELEMENTS, EVENT_KINDS
from .domain import SEVERITIES as SEVERITY_NAMES


def runtime_modules():
    """Runtime modules wired into the register package entry point."""
    assert apps.BridgesConfig.name == "bridges"
    assert callable(context.portal_context)
    assert middleware.HEADER_REQUEST_ID == "X-Request-Id"
    assert seed_data.SEED == 619137
    assert urls.urlpatterns
    return apps, context, middleware, seed_data, urls


class Bridge(models.Model):
    """One structure in the municipal inspection register."""

    name = models.CharField(max_length=80, unique=True)
    district = models.CharField(max_length=40, db_index=True)
    river = models.CharField(max_length=60)
    built_year = models.IntegerField(
        validators=[MinValueValidator(1800), MaxValueValidator(2100)]
    )
    length_m = models.DecimalField(max_digits=8, decimal_places=2)
    condition_score = models.IntegerField(
        validators=[MinValueValidator(0), MaxValueValidator(100)]
    )

    class Meta:
        ordering = ["id"]
        indexes = [
            models.Index(fields=["district", "condition_score"]),
            models.Index(fields=["river", "district"]),
        ]
        constraints = [
            models.CheckConstraint(
                condition=models.Q(condition_score__gte=0)
                & models.Q(condition_score__lte=100),
                name="bridge_condition_score_range",
            ),
            models.CheckConstraint(
                condition=models.Q(length_m__gt=0),
                name="bridge_length_positive",
            ),
        ]

    def __str__(self):
        return self.name


class SpanChecklist(models.Model):
    """Inspection checklist for one element group of one bridge span."""

    bridge = models.ForeignKey(
        Bridge, related_name="checklists", on_delete=models.CASCADE
    )
    span_no = models.IntegerField(
        validators=[MinValueValidator(1), MaxValueValidator(6)]
    )
    element = models.CharField(
        max_length=40, choices=[(name, name) for name in ELEMENTS]
    )
    status = models.CharField(
        max_length=20,
        choices=[(name, name) for name in CHECKLIST_STATUSES],
        default="pending",
        db_index=True,
    )

    class Meta:
        ordering = ["bridge_id", "span_no"]
        unique_together = [("bridge", "span_no")]
        indexes = [models.Index(fields=["status", "element"])]


class Finding(models.Model):
    """One defect finding recorded against a bridge by an inspector."""

    SEVERITIES = [
        ("low", "Low"),
        ("medium", "Medium"),
        ("high", "High"),
        ("critical", "Critical"),
    ]

    bridge = models.ForeignKey(
        Bridge, related_name="findings", on_delete=models.CASCADE
    )
    checklist = models.ForeignKey(
        SpanChecklist,
        related_name="findings",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
    )
    severity = models.CharField(
        max_length=10,
        choices=[(name, name.title()) for name in SEVERITY_NAMES],
        db_index=True,
    )
    note = models.TextField()
    idempotency_key = models.CharField(
        max_length=80, null=True, blank=True, unique=True
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["id"]
        indexes = [
            models.Index(fields=["bridge", "severity"]),
            models.Index(fields=["severity", "created_at"]),
        ]


class InspectionEvent(models.Model):
    """Programme activity entry for exports, imports and recorded work."""

    kind = models.CharField(
        max_length=40,
        choices=[(name, name) for name in EVENT_KINDS],
        db_index=True,
    )
    bridge = models.ForeignKey(
        Bridge,
        related_name="events",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
    )
    summary = models.CharField(max_length=240)
    actor = models.CharField(max_length=60, default="portal")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["id"]
        indexes = [models.Index(fields=["kind", "created_at"])]
