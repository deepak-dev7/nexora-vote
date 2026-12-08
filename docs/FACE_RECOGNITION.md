# Face recognition

| Model | Role | Verified SHA-256 |
|---|---|---|
| `face_detection_yunet_2023mar.onnx` | Face and five-landmark detection | `8f2383e4dd3cfbb4553ea8718107fc0423210dc964f9f4280604804ed2552fa4` |
| `face_recognition_sface_2021dec.onnx` | Alignment and 128-dimensional face embeddings | `0ba9fbfa01b5270c96627c4ef784da859931e02f04419c829e83484087c34e79` |

`scripts/fetch_models.py` downloads these OpenCV Zoo artifacts and compares their SHA-256 hashes with the official Git LFS pointers. Downloads are needed once. The default lookup directory is `models`. [OpenCV Zoo YuNet](https://github.com/opencv/opencv_zoo/tree/main/models/face_detection_yunet) · [OpenCV Zoo SFace](https://github.com/opencv/opencv_zoo/tree/main/models/face_recognition_sface)

1. The browser captures JPEGs from the participant’s preview only on request.
2. The server validates the image and runs YuNet. It requires exactly one visible face and checks size, framing, lighting, blur, and basic orientation using landmarks.
3. SFace aligns the face and extracts a normalized 128-dimensional vector. Enrollment averages three consistent normalized samples and normalizes the result.
4. Fernet encrypts the template with an installation-specific key. Verification compares the current vector with the single template for a claimed identity.

The prototype uses **0.450 cosine similarity**. OpenCV’s SFace LFW example uses 0.363. In this app’s three-sample enrollment workflow, a synthetic non-matching comparison scored 0.376 and a matching comparison with changed scale, framing and lighting scored 0.907. The default leaves a margin above that observed mismatch. These examples do not establish a real-world error rate. A score describes vector similarity. Higher thresholds can reject more genuine comparisons as well as more mismatches. Calibrate using representative, consenting participants under the intended capture conditions. Changes to threshold, retention, authorization duration, or officer verification policy are blocked while an election is open. [OpenCV’s SFace tutorial](https://legacy-docs.opencv.org/4.x/d0/dd4/tutorial_dnn_face.html)

False acceptance is an incorrect match. False rejection is a missed genuine match. Lighting, occlusion, pose, distance, glasses, camera optics, and population characteristics can affect outcomes. The synthetic test checks functioning inference and a small set of variations. It does not measure operational error rates.

Liveness is disabled. A photograph or replay can pass a face comparison. Supervised sessions and officer fallback are required for meaningful identity checks in this prototype.

For hardware verification, use localhost in a current camera-enabled browser, allow camera access, and ask a consenting participant to enroll. Compare with and without glasses when applicable, change lighting and framing, check a different consented participant against the first claim, check two people in frame, and verify that stopping or navigating away releases the camera. Record expected and actual outcomes in the test report.
