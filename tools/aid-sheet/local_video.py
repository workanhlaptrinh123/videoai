"""Local output references. No network, uploads or publication."""
from pathlib import Path
import hashlib

OUTPUT = Path(r'C:\PhongBanAI\video-factory\output')

def resolve(reference, root=None):
    root = (Path(root) if root is not None else OUTPUT).resolve()
    reference = str(reference).replace('\\', '/')
    if not reference or ':' in reference or reference.startswith('/') or '..' in reference.split('/'):
        raise ValueError('Invalid local video reference')
    path = (root / reference).resolve(strict=True)
    path.relative_to(root)
    if not path.is_file() or path.suffix.lower() != '.mp4':
        raise ValueError('Local video must be an MP4 file')
    return path

def reference(path):
    path = Path(path).resolve(strict=True)
    ref = path.relative_to(OUTPUT.resolve()).as_posix()
    resolve(ref)
    return ref

def verify_handoff(path, handoff):
    expected = handoff.get('video_sha256') or handoff.get('final_sha256')
    if not expected:
        raise ValueError('Missing handoff video_sha256')
    with open(path, 'rb') as stream:
        actual = hashlib.file_digest(stream, 'sha256').hexdigest()
    if actual.lower() != str(expected).lower():
        raise ValueError('Local video SHA256 does not match QA handoff')
    return actual
