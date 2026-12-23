"""Page-referenced visual observations from bounded PDF renders."""

from __future__ import annotations

from typing import Any

from quest.map_vision import MapVisionError, OllamaMapVision
from quest.observation_validation import validate_observation
from quest.pdf_map_renderer import pages_with_visual_content, render_pdf_pages


def analyze_pdf_images(pdf_data: bytes, vision: OllamaMapVision) -> list[dict[str, Any]]:
    pages = []
    visual_pages = pages_with_visual_content(pdf_data)
    for page in render_pdf_pages(pdf_data):
        if page.page_number not in visual_pages:
            continue
        try:
            response = vision.analyze(
                page.png,
                "Identify relevant adventure illustrations or maps, including vector maps. "
                "Describe visible environments, locations, layout, objects and creatures; "
                "do not infer details that are not visible. "
                'Return JSON {"relevant": boolean, "observations": '
                '[{"kind": "short category", "description": "visible detail", '
                '"location": "location name or empty string", "quantity": number or null, '
                '"placement": "known placement or null", "certainty": '
                '"source_supported, inferred, or unknown"}]}. '
                "Use an empty observations array for pages without relevant images or maps.",
            )
            output = response.output
            relevant = output.get("relevant")
            observations = output.get("observations")
            if type(relevant) is not bool or not isinstance(observations, list) or len(observations) > 100:
                raise ValueError("Invalid visual observation response")
            if not relevant and observations:
                raise ValueError("Irrelevant page contains visual observations")
            for observation in observations:
                validate_observation(observation)
            pages.append({
                "page": page.page_number, "relevant": relevant, "observations": observations,
                "provider": response.provider, "model": response.model, "error": "",
            })
        except (MapVisionError, ValueError) as error:
            pages.append({"page": page.page_number, "error": str(error) or "Visual analysis failed"})
    return pages
