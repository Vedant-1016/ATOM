from __future__ import annotations

import os
import sys
from pathlib import Path

# Ensure backend root is importable on Vercel Python serverless runtime.
ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

# Use writable /tmp on Vercel if local storage backend is used before R2/Supabase is attached.
os.environ.setdefault("STORAGE_LOCAL_PATH", "/tmp/atom_storage")

from app.main import app  # noqa: E402, F401
