import time
from collections import defaultdict
from fastapi import Request, HTTPException


class RateLimiter:

    def __init__(self, requests_per_minute: int = 60):
        self.requests_per_minute = requests_per_minute
        self.requests: dict[str, list[float]] = defaultdict(list)

    def _get_client_id(self, request: Request) -> str:
        forwarded = request.headers.get("X-Forwarded-For")
        if forwarded:
            return forwarded.split(",")[0].strip()
        return request.client.host if request.client else "unknown"

    async def __call__(self, request: Request):
        client_id = self._get_client_id(request)
        now = time.time()
        window = 60

        self.requests[client_id] = [
            t for t in self.requests[client_id] if now - t < window
        ]

        if len(self.requests[client_id]) >= self.requests_per_minute:
            raise HTTPException(
                status_code=429,
                detail="请求过于频繁，请稍后再试"
            )

        self.requests[client_id].append(now)


rate_limiter = RateLimiter(requests_per_minute=60)
