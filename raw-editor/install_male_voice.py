"""Install the pinned Piper voice once; synthesis itself stays on the machine."""
from hashlib import file_digest, sha256
from pathlib import Path
import tempfile
from urllib.request import urlopen

# Cake by VPBank, MIT. Pin the model and config together to the same revision.
MALE_MODEL = "vi_VN-csa-voice-piper-v3-medium.onnx"
VOICE_URL = ("https://huggingface.co/CakeByVPBank/piper-pgl-v4-vi_VN-version39_epoch39/"
             "resolve/8ea50134bea762f6a1faac671e1a33c41871289c/")
FILES = {
    MALE_MODEL: (77100991, "99424831c88afec929eba3aef83a1b3d92f261b0bdc771bc2458f7f1ba63b6d2"),
    MALE_MODEL + ".json": (4917, "919c6f45f16e6549e5f72ae4961bf191abbb661830574e7786ab13da496a408e"),
}


def install(runtime):
    runtime.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix=".piper-", dir=runtime) as staging:
        pending = {}
        for name, (size, checksum) in FILES.items():
            target = runtime / name
            if target.is_file() and target.stat().st_size == size:
                with target.open("rb") as f:
                    if file_digest(f, "sha256").hexdigest() == checksum:
                        continue
            temporary = Path(staging) / name
            digest = sha256()
            length = 0
            with urlopen(VOICE_URL + name, timeout=60) as source, temporary.open("wb") as output:
                while block := source.read(1024 * 1024):
                    length += len(block)
                    if length > size:
                        raise ValueError(f"Unexpected download size: {name}")
                    digest.update(block)
                    output.write(block)
            if length != size or digest.hexdigest() != checksum:
                raise ValueError(f"Download could not be verified: {name}")
            pending[temporary] = target
        for temporary, target in pending.items():
            temporary.replace(target)
    print(f"Vietnamese male Piper voice ready: {runtime}")


if __name__ == "__main__":
    from generate_voice import presenter_runtime

    install(presenter_runtime())
