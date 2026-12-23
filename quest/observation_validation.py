"""Validation shared by visual and textual source observations."""

from __future__ import annotations

from typing import Any


def validate_observation(observation: Any, *, text: bool = False) -> None:
    required = {"kind", "description", "location"}
    if text:
        required.add("quote")
    optional = {"quantity", "placement", "certainty"}
    if not isinstance(observation, dict) or not required <= observation.keys() or observation.keys() - required - optional:
        raise ValueError("Invalid source observation")
    for key in required:
        value = observation[key]
        if not isinstance(value, str) or len(value) > 2000:
            raise ValueError("Invalid source observation text")
    if not observation["kind"].strip() or not observation["description"].strip():
        raise ValueError("Source observation requires a kind and description")
    quantity = observation.get("quantity")
    if quantity is not None and (type(quantity) is not int or quantity < 1 or quantity > 10000):
        raise ValueError("Invalid source observation quantity")
    placement = observation.get("placement")
    if placement is not None and (not isinstance(placement, str) or len(placement) > 2000):
        raise ValueError("Invalid source observation placement")
    if observation.get("certainty", "unknown") not in ("source_supported", "inferred", "unknown"):
        raise ValueError("Invalid source observation certainty")
