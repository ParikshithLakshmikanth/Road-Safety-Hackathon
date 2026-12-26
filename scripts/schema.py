from backend.app.api import app
from pathlib import Path
import json
Path("docs/openapi.json").write_text(json.dumps(app.openapi(),ensure_ascii=False,indent=2),encoding="utf8")
