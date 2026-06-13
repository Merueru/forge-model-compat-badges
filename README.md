# Forge Model Compat Badges

Forge Model Compat Badges adds small model-family badges to Forge/A1111 Extra
Networks cards. It tries to detect what base model a card was made for, then
compares that with the currently selected checkpoint.

This is a helper, not a guarantee. The badge is a quick compatibility hint, and
you can override it manually when the detector guesses wrong.

## Screenshots

### Compatibility badges on cards

![Model compatibility badges on Extra Networks cards](./imgs/badgesimg003.png)

Badges appear on supported Extra Networks cards, currently checkpoints and
LoRAs.

- Green means the card appears to match the current checkpoint family.
- Yellow means it may be compatible, but is not an exact family match.
- Red means the detected family is known and likely incompatible.
- Gray with `?` means the model family is unknown or cannot be compared yet.

### Badge placement

![Badge placement on a card](./imgs/badgesimg001.png)

The badge sits near the existing card action buttons without replacing the
normal Extra Networks card layout.

- The short label shows the detected model family, such as `XL`, `Pony`, `IL`,
  `Wan`, or `?`.
- Hovering the badge shows more detail when the browser tooltip is available.
- The badge updates as the current checkpoint changes.

### Manual override menu

![Manual model type override menu](./imgs/badgesimg002.png)

Click a badge to choose the card's model family manually.

- Pick a model family if the automatic guess is wrong.
- Choose `Auto` to remove the manual override and return to detection.
- Manual overrides are saved locally in `model_type_overrides.json`.

## How It Detects Model Families

The detector looks for model-family hints in the card and model metadata, such
as:

- user metadata
- safetensors metadata
- `ss_base_model_version`
- `modelspec.architecture`
- Civitai-style sidecar data, when present
- filename, description, and training checkpoint text as weaker hints

Strong metadata is preferred over weaker text matches.

## Supported Labels

The menu includes common Stable Diffusion and newer model families, including:

`SD1`, `SD2`, `SDXL`, `LCM`, `Pony`, `IL`, `Noob`, `Flux`, `Flux2`, `Qwen`,
`Anima`, `Z`, `Wan`, `WanV`, `Video`, `Lumina`, `PixArt`, `Cascade`, `Aura`,
`Chroma`, `HiDream`, `Kolors`, `PGv2`, and `Ernie`.

Unknown cards use `?`.

## Installation

Clone this extension into the Forge `extensions/` folder, then restart the web
UI.

## Data

Manual model-family overrides are stored locally in:

`model_type_overrides.json`

This file is generated and updated by the extension.

## Notes

- The badge is only a compatibility hint.
- Detection quality depends on the metadata available for each card.
- Manual overrides are useful for cards with missing, vague, or incorrect
  metadata.
