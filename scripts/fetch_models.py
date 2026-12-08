"""Download official OpenCV Zoo models and verify Git LFS SHA-256 object IDs."""
from hashlib import sha256
from pathlib import Path
from urllib.request import urlopen

ROOT = Path(__file__).resolve().parents[1] / "models"
ORIGIN = "https://media.githubusercontent.com/media/opencv/opencv_zoo/main/models"
MODELS = {
    "face_detection_yunet/face_detection_yunet_2023mar.onnx":
        "8f2383e4dd3cfbb4553ea8718107fc0423210dc964f9f4280604804ed2552fa4",
    "face_recognition_sface/face_recognition_sface_2021dec.onnx":
        "0ba9fbfa01b5270c96627c4ef784da859931e02f04419c829e83484087c34e79",
}


def main():
    ROOT.mkdir(exist_ok=True)
    for upstream, expected in MODELS.items():
        path = ROOT / Path(upstream).name
        if path.is_file() and sha256(path.read_bytes()).hexdigest() == expected:
            print(f"Verified {path.name}")
            continue
        with urlopen(f"{ORIGIN}/{upstream}", timeout=60) as response:
            contents = response.read(50_000_001)
        if sha256(contents).hexdigest() != expected:
            raise SystemExit(f"SHA-256 verification failed for {upstream}")
        path.write_bytes(contents)
        print(f"Downloaded and verified {path.name}")


if __name__ == "__main__":
    main()
