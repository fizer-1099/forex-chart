"""Private localhost launcher for Forex Chart. Serve only the web assets."""
from functools import partial
from http.server import SimpleHTTPRequestHandler,ThreadingHTTPServer
from pathlib import Path
import webbrowser

if __name__ == '__main__':
    root=Path(__file__).resolve().parent/'app'
    handler=partial(SimpleHTTPRequestHandler,directory=str(root))
    with ThreadingHTTPServer(('127.0.0.1',8788),handler) as server:
        address='http://localhost:8788/'
        print(address,'  Ctrl+C to stop')
        webbrowser.open(address)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass
