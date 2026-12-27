"""Launch the local API and open the browser only after successful startup."""
import threading
import time
import webbrowser

import uvicorn


def open_when_ready(server):
    while not server.started and not server.should_exit:
        time.sleep(0.1)
    if server.started:
        try:
            webbrowser.open("http://127.0.0.1:8000/app/")
        except Exception:
            print("Open http://127.0.0.1:8000/app/ manually.")


def main():
    config = uvicorn.Config("main:app", host="127.0.0.1", port=8000)
    server = uvicorn.Server(config)
    threading.Thread(target=open_when_ready, args=(server,), daemon=True).start()
    server.run()


if __name__ == "__main__":
    main()
