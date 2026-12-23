# Third-Party Notices and Content Provenance

The root `LICENSE` applies only to original application code. It does not change the terms of third-party software, fonts, artwork, or game-system material. The entries below summarize the declarations currently present in the repository; they are not a legal determination that every item is cleared for redistribution.

## Fonts

- `UnityClient/Assets/Resources/Cinzel-OFL.txt` contains the SIL Open Font License 1.1 notice for Cinzel.
- `UnityClient/Assets/Resources/MedievalSharp-OFL.txt` contains the SIL Open Font License 1.1 notice for MedievalSharp.

The included font notices and license texts remain applicable to those fonts; they are not relicensed under the root MIT license.

## Portrait artwork

The portrait records in `content/portrait-packs/dnd35-original.json`, `content/portrait-packs/dark-heresy-original.json`, and `content/portrait-packs/open-original-expansion.json` identify the artwork as original project artwork and declare CC0 1.0, with source paths, attribution, and license URLs. Those per-portrait declarations remain separate from the root code license.

## D&D 3.5 content

`content/dnd35-core/package.json` states that some prices, weights, carrying-capacity data, and size adjustments use the D&D 3.5 System Reference Document under the Open Game License. `content/dnd35-core/srd-equipment-inventory.json` and the package metadata retain the associated d20srd.org source references.

This notice records the package's declaration; it does not independently verify which license version or notices apply to each item. Review the applicable source terms and required notices before redistributing this content.

## Dark Heresy examples

`content/dark-heresy-core/package.json` marks its equipment and starting-wealth examples as provisional and lists external source references, including Company of the Damned and the Warhammer 40,000 Fandom wiki. The package does not state a redistribution license for this material. Its redistribution terms remain unresolved, and the root MIT license does not apply to it.

## Unity package dependencies

`UnityClient/Packages/manifest.json` declares Unity package dependencies. Each package remains subject to its own publisher's terms; the root MIT license does not relicense those dependencies. Consult the license notices distributed with the corresponding Unity packages.

## PDF rendering dependencies

`requirements.txt` declares pypdfium2 and Pillow for PDF page rendering. pypdfium2 includes PDFium and associated components under BSD-3-Clause, Apache-2.0, and other dependency licenses; Pillow is distributed under the MIT-CMU license. Consult the notices included in the installed distributions for the applicable terms.

## Local OCR

Tesseract is installed separately and is distributed under the Apache License 2.0. Language data is also installed separately; consult the notices supplied with the chosen data files.
