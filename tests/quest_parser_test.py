from io import BytesIO
from types import SimpleNamespace

import pytest
from pypdf import PdfReader, PdfWriter
from pypdf.generic import DecodedStreamObject, DictionaryObject, NameObject

from quest.parser import parse_quest_text
from quest.pdf_extractor import extract_pdf_pages, extract_pdf_text


def _pdf_with_text(*lines: str) -> bytes:
    writer = PdfWriter()
    for line in lines:
        page = writer.add_blank_page(width=300, height=300)
        font = DictionaryObject(
            {
                NameObject("/Type"): NameObject("/Font"),
                NameObject("/Subtype"): NameObject("/Type1"),
                NameObject("/BaseFont"): NameObject("/Helvetica"),
            }
        )
        page[NameObject("/Resources")] = DictionaryObject(
            {
                NameObject("/Font"): DictionaryObject(
                    {NameObject("/F1"): writer._add_object(font)}
                )
            }
        )
        escaped = line.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")
        stream = DecodedStreamObject()
        stream.set_data(
            f"BT /F1 12 Tf 10 250 Td ({escaped}) Tj ET".encode("ascii")
        )
        page[NameObject("/Contents")] = writer._add_object(stream)
    output = BytesIO()
    writer.write(output)
    return output.getvalue()


def test_extract_pdf_text_preserves_page_order() -> None:
    pdf_data = _pdf_with_text("First page", "Second page")

    assert extract_pdf_text(pdf_data) == "First page\nSecond page"
    assert len(PdfReader(BytesIO(pdf_data)).pages) == 2


def test_extract_pdf_pages_uses_ocr_only_for_pages_without_text(monkeypatch) -> None:
    calls = []

    def run(command, **kwargs):
        calls.append((command, kwargs["input"]))
        return SimpleNamespace(returncode=0, stdout=b"Scanned words\n", stderr=b"")

    monkeypatch.setattr("quest.pdf_extractor.subprocess.run", run)
    pages = extract_pdf_pages(_pdf_with_text("Native words", ""))
    assert pages == [
        {"page": 1, "method": "native", "text": "Native words", "error": ""},
        {"page": 2, "method": "ocr", "text": "Scanned words", "error": ""},
    ]
    assert len(calls) == 1
    assert calls[0][0] == ["tesseract", "stdin", "stdout", "-l", "eng"]


def test_extract_pdf_pages_reports_missing_ocr_per_page(monkeypatch) -> None:
    def unavailable(*args, **kwargs):
        raise FileNotFoundError("tesseract")

    monkeypatch.setattr("quest.pdf_extractor.subprocess.run", unavailable)
    pages = extract_pdf_pages(_pdf_with_text("Native words", ""))
    assert pages[0]["text"] == "Native words"
    assert pages[1]["method"] == "ocr"
    assert "not installed" in pages[1]["error"]


def test_extract_pdf_pages_ocr_replaces_suspect_native_text(monkeypatch) -> None:
    monkeypatch.setattr(
        "quest.pdf_extractor.subprocess.run",
        lambda *args, **kwargs: SimpleNamespace(returncode=0, stdout=b"Recovered words", stderr=b""),
    )
    pages = extract_pdf_pages(_pdf_with_text("@#$%&*"))
    assert pages == [{"page": 1, "method": "ocr", "text": "Recovered words", "error": ""}]


def test_extract_pdf_pages_retains_suspect_native_text_on_ocr_failure(monkeypatch) -> None:
    def unavailable(*args, **kwargs):
        raise FileNotFoundError("tesseract")

    monkeypatch.setattr("quest.pdf_extractor.subprocess.run", unavailable)
    page = extract_pdf_pages(_pdf_with_text("@#$%&*"))[0]
    assert page["method"] == "native"
    assert page["text"] == "@#$%&*"
    assert "not installed" in page["error"]


def test_parse_adventure_metadata_and_narrative_sections() -> None:
    text = """
# Quest: The Forgotten Vault
System: dnd35
Synopsis: Recover the vault's lost seal.
Required Level: 5
Party Size: 4
Main Quest: Recover the seal.

## Side Quests
- Rescue the missing scout.
- Learn who opened the vault.

## NPCs
- Mara Venn - A guide who knows the old road.
- Tovin - The missing scout.

## Area 1: Vault Entrance
Dimensions: 8x8
"""

    manifest = parse_quest_text(text)
    serialized = manifest.to_dict()

    assert manifest.required_level == 5
    assert manifest.party_size == 4
    assert manifest.main_quests == ["Recover the seal."]
    assert manifest.side_quests == [
        "Rescue the missing scout.",
        "Learn who opened the vault.",
    ]
    assert manifest.npcs == [
        {"name": "Mara Venn", "description": "A guide who knows the old road."},
        {"name": "Tovin", "description": "The missing scout."},
    ]
    assert len(manifest.rooms) == 1
    assert serialized["required_level"] == 5
    assert serialized["party_size"] == 4
    assert serialized["npcs"][0]["name"] == "Mara Venn"


def test_parse_adventure_metadata_direct_labels() -> None:
    manifest = parse_quest_text(
        "Level: 3\nParty Size: 2\nSide Quest: Find the archivist.\n"
        "NPC: Archivist Eryn — A keeper of records."
    )

    assert manifest.required_level == 3
    assert manifest.party_size == 2
    assert manifest.side_quests == ["Find the archivist."]
    assert manifest.npcs == [
        {"name": "Archivist Eryn", "description": "A keeper of records."}
    ]


def test_parse_npc_role_and_description() -> None:
    manifest = parse_quest_text(
        "NPC: Eryn - role: archivist; description: Keeps the original letters."
    )

    assert manifest.npcs == [
        {
            "name": "Eryn",
            "description": "Keeps the original letters.",
            "role": "archivist",
        }
    ]


@pytest.mark.parametrize(
    ("text", "title", "level", "level_range", "party", "party_max"),
    [
        (
            "Publisher\nwww.example.com\nSacred Shrine\n"
            "A Short Adventure for Four\n2nd Level Characters\n",
            "Sacred Shrine", 2, (None, None), 4, None,
        ),
        (
            "The Manor\nThe Manor —\nA town adventure for four\n"
            "characters levels 1-2.",
            "The Manor", None, (1, 2), 4, None,
        ),
        (
            "Title: The Vault\nThis adventure is designed for 3-5 characters "
            "of levels 2 to 4.",
            "The Vault", None, (2, 4), 3, 5,
        ),
    ],
)
def test_extract_narrative_adventure_metadata(
    text: str, title: str, level: int | None,
    level_range: tuple[int | None, int | None], party: int | None,
    party_max: int | None,
) -> None:
    manifest = parse_quest_text(text)
    assert manifest.title == title
    assert manifest.required_level == level
    assert (manifest.recommended_level_min, manifest.recommended_level_max) == level_range
    assert (manifest.party_size, manifest.party_size_max) == (party, party_max)


def test_explicit_metadata_takes_priority_over_prose_and_room_values() -> None:
    manifest = parse_quest_text(
        "# Quest: Real Title\nRequired Level: 3\nParty Size: 2-4\n"
        "This adventure is for six characters of levels 1-2.\n"
        "## Area 1\nLevel: 9\nParty Size: 8\n# Other heading\n"
    )
    assert manifest.title == "Real Title"
    assert manifest.required_level == 3
    assert manifest.recommended_level_min is None
    assert (manifest.party_size, manifest.party_size_max) == (2, 4)


def test_missing_metadata_is_not_guessed_from_unrelated_narrative() -> None:
    manifest = parse_quest_text(
        "A goblin guards the entrance.\nFour guards are level 3.\n"
        "The adventure contains a 5th level character.\n"
        "## Area\nThe adventure is for four 2nd level characters."
    )
    assert manifest.title == "Untitled Quest"
    assert manifest.required_level is None
    assert manifest.party_size is None


@pytest.mark.parametrize("text", ["Level: 0", "Party Size: 5-3"])
def test_invalid_explicit_metadata_ranges_are_rejected(text: str) -> None:
    with pytest.raises(ValueError):
        parse_quest_text(text)
