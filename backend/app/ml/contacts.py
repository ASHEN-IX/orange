"""Deterministic synthetic CRM contact records (structured features only; no text)."""

from __future__ import annotations

import random
from typing import Any

from app.ml.tasks import CONTACT_FEATURES


def synthetic_contacts(
    customers: tuple[dict[str, Any], ...], seed: int, n: int = 300
) -> list[dict]:
    # Separate RNG stream so the existing synthetic dataset is untouched.
    rng = random.Random(seed ^ 0xC0DE)
    out = []
    for i in range(n):
        c = customers[rng.randrange(len(customers))]
        out.append(
            {
                "contact_id": f"CONTACT-{i:06d}",
                "customer_id": c["customer_id"],
                "governorate": c["governorate"],
                "product": c["product"],
                "features": dict(
                    zip(
                        CONTACT_FEATURES,
                        (
                            float(rng.randint(0, 23)),
                            float(rng.randint(15, 1800)),
                            float(rng.randint(0, 6)),
                            float(rng.randint(1, 120)),
                            float(len([x for x in c["incidents"] if x["status"] == "open"])),
                            float(0 if c["product"] == "Mobile" else 1),
                        ),
                        strict=True,
                    )
                ),
            }
        )
    return out
