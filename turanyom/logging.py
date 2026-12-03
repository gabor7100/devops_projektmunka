import json
from datetime import datetime, timezone


def event(name, **fields):
    print(json.dumps({"time": datetime.now(timezone.utc).isoformat(), "event": name, **fields},
                     ensure_ascii=False), flush=True)
