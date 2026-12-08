# Model files

From the project root, run `python scripts/fetch_models.py` to download YuNet March 2023 and SFace December 2021 from OpenCV Zoo. The script checks each model against the upstream Git LFS SHA-256 before saving it. Model weights are ignored by Git and bundled in the Windows build along with their notices.

See [model configuration and limitations](../docs/FACE_RECOGNITION.md) and [third-party notices](../docs/THIRD_PARTY.md).
