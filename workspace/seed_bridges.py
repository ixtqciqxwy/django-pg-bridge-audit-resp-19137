#!/usr/bin/env python3
"""Seed deterministic bridge fixtures (seed 619137) into the configured DB."""
import os

import django

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")
django.setup()

from bridges.seed_data import seed_all  # noqa: E402

if __name__ == "__main__":
    bridges, checklists, findings = seed_all()
    print(f"seeded bridges={bridges} checklists={checklists} findings={findings}")
