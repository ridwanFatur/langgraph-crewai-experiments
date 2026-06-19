import psycopg
import jwt
from contextvars import ContextVar
from starlette.types import ASGIApp, Receive, Scope, Send
from starlette.datastructures import Headers
from functools import wraps
from config import SECRET_KEY, ALGORITHM, DB_CONFIG

def decode_token(token: str) -> dict:
    return jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])

def require_auth(func):
    @wraps(func)
    async def wrapper(*args, **kwargs):
        user = current_user.get()

        if not user:
            raise ValueError("Unauthorized: no authenticated user found")

        return await func(*args, **kwargs)

    return wrapper

def get_connection():
    return psycopg.connect(**DB_CONFIG)


current_user: ContextVar[dict | None] = ContextVar(
    "current_user",
    default=None
)

class AuthMiddleware:
    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] not in ("http", "lifespan"):
            await self.app(scope, receive, send)
            return
        
        if scope["type"] == "lifespan":
            await self.app(scope, receive, send)
            return
        
        headers = Headers(scope=scope)
        auth_header = headers.get("authorization")
        
        if not auth_header or not auth_header.startswith("Bearer "):
            await self.app(scope, receive, send)
            return
        
        token = auth_header.removeprefix("Bearer ").strip()
        try:
            payload = decode_token(token)

            user = {
                "user_id": payload["user_id"],
                "email": payload["email"],
                "name": payload["name"],
            }
            token = current_user.set(user)
            try:
                await self.app(scope, receive, send)
            finally:
                current_user.reset(token)            
        except:
            await self.app(scope, receive, send) 