from collections import deque
from math import ceil
from threading import Lock
from time import monotonic

from fastapi import HTTPException, Request, status


_requests: dict[tuple[str, str], deque[float]] = {}
_lock = Lock()
_MAX_BUCKETS = 4096


def auth_rate_limit(action: str, limit: int, window_seconds: int = 900):
    def check(request: Request) -> None:
        client_ip = request.client.host if request.client else "unknown"
        key = (action, client_ip)
        now = monotonic()
        cutoff = now - window_seconds

        with _lock:
            if len(_requests) >= _MAX_BUCKETS and key not in _requests:
                for stale_key, stale_requests in list(_requests.items()):
                    while stale_requests and stale_requests[0] <= cutoff:
                        stale_requests.popleft()
                    if not stale_requests:
                        _requests.pop(stale_key, None)
                if len(_requests) >= _MAX_BUCKETS:
                    _requests.pop(next(iter(_requests)))

            attempts = _requests.setdefault(key, deque())
            while attempts and attempts[0] <= cutoff:
                attempts.popleft()
            if len(attempts) >= limit:
                retry_after = max(1, ceil(window_seconds - (now - attempts[0])))
                raise HTTPException(
                    status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                    detail="Too many authentication attempts. Please try again later.",
                    headers={"Retry-After": str(retry_after)},
                )
            attempts.append(now)

    return check
