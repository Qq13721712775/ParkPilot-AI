"""Run the local question-answering service with a session-only key."""
import os
from getpass import getpass

import uvicorn


if __name__ == "__main__":
    if not (os.getenv("GOOGLE_API_KEY") or os.getenv("GEMINI_API_KEY")):
        key = getpass("Gemini API key (hidden): ").strip()
        if not key:
            raise SystemExit("No key supplied.")
        os.environ["GOOGLE_API_KEY"] = key
    uvicorn.run("api:app", host="127.0.0.1", port=8003, access_log=False)
