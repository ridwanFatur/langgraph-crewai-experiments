import argparse
import socket
import uvicorn
from starlette.applications import Starlette
from starlette.responses import RedirectResponse
from starlette.routing import Mount, Route
from utils import AuthMiddleware
from tools import mcp

def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Run MCP server"
    )
    parser.add_argument(
        "--port",
        type=int,
        default=8150,
    )
    parser.add_argument(
        "--host",
        type=str,
        default="127.0.0.1",
    )
    args = parser.parse_args(argv)

    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind((args.host, args.port))

    sse_subapp = mcp.sse_app()

    app = Starlette(
        routes=[
            Route("/", lambda request: RedirectResponse(url="/sse")),
            Route("/sse/", lambda request: RedirectResponse(url="/sse")),
            Mount("/", app=sse_subapp),
        ],
    )

    app.add_middleware(AuthMiddleware)

    print(f"\n🚀 Starting MCP server")
    print(f"📡 Server listening on {args.host}:{args.port}")
    print(f"🔗 SSE endpoint: http://{args.host}:{args.port}/sse")

    uvicorn.run(app, host=args.host, port=args.port)
    return 0

if __name__ == "__main__":
    raise SystemExit(main())