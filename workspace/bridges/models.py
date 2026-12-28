"""Domain models for the municipal bridge inspection portal.

A Bridge owns six SpanChecklist rows (one per inspected element group) and
any number of Finding rows recorded by field inspectors. Finding carries a
nullable unique idempotency_key so the database itself, not just application
code, guarantees that a retried offline sync stores exactly one row. The
initial workspace ships the column but its view never writes it, which is
one of the defects the adaptation task must repair.
"""
from django.db import models


class Bridge(models.Model):
    name = models.CharField(max_length=80)
    district = models.CharField(max_length=40, db_index=True)
    river = models.CharField(max_length=60)
    built_year = models.IntegerField()
    length_m = models.DecimalField(max_digits=8, decimal_places=2)
    condition_score = models.IntegerField()

    class Meta:
        ordering = ["id"]

    def __str__(self):
        return self.name


class SpanChecklist(models.Model):
    bridge = models.ForeignKey(Bridge, related_name="checklists", on_delete=models.CASCADE)
    span_no = models.IntegerField()
    element = models.CharField(max_length=40)
    status = models.CharField(max_length=20, default="pending")

    class Meta:
        ordering = ["bridge_id", "span_no"]
        unique_together = [("bridge", "span_no")]


class Finding(models.Model):
    SEVERITIES = [
        ("low", "Low"),
        ("medium", "Medium"),
        ("high", "High"),
        ("critical", "Critical"),
    ]

    bridge = models.ForeignKey(Bridge, related_name="findings", on_delete=models.CASCADE)
    checklist = models.ForeignKey(
        SpanChecklist, related_name="findings", null=True, blank=True, on_delete=models.SET_NULL
    )
    severity = models.CharField(max_length=10, choices=SEVERITIES, db_index=True)
    note = models.TextField()
    idempotency_key = models.CharField(max_length=80, null=True, blank=True, unique=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["id"]
