"""One worker process per release. Stop with Enter, stdin EOF or Ctrl-C."""
import argparse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from threading import Thread

from dapr.ext.workflow import WorkflowRuntime
from routes import register


class Health(BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(204 if self.path == "/healthz" else 404)
        self.end_headers()

    def log_message(self, *args):
        pass


def serve(release):
    with ThreadingHTTPServer(("127.0.0.1", 5109), Health) as health:
        Thread(target=health.serve_forever, daemon=True).start()
        runtime = WorkflowRuntime()
        register(runtime, release)
        runtime.start()
        try:
            print("READY " + release, flush=True)
            input()
        except (KeyboardInterrupt, EOFError):
            pass
        finally:
            runtime.shutdown()
            health.shutdown()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("release", choices=("v1", "v2"))
    serve(parser.parse_args().release)
