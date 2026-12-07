import argparse
from pathlib import Path

from output.service import RadioService, serve


def main():
    parser = argparse.ArgumentParser(description="Run the community radio HTTP service")
    parser.add_argument("--host", choices=("127.0.0.1",), default="127.0.0.1")
    parser.add_argument("--port", type=int, required=True)
    parser.add_argument("--db", type=Path, required=True)
    args = parser.parse_args()
    with serve(RadioService(args.db), args.port) as server:
        class Handler(server.RequestHandlerClass):
            def do_GET(self):
                if self.path == "/health":
                    self._send(200, {"status": "ready"})
                else:
                    self._send(404, {"error": "operation_not_found", "message": "operation_not_found"})

        server.RequestHandlerClass = Handler
        print(f"Listening on {args.host}:{server.server_port}", flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            return


if __name__ == "__main__":
    main()
