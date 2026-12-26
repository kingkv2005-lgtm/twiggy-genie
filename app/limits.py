"""Small single-instance request limiter for public demo endpoints."""
import os
import time
from collections import defaultdict, deque
from threading import Lock
from .auth import CommerceError

WINDOW=60
_buckets=defaultdict(deque)
_lock=Lock()
_last_cleanup=0

def limit(key, maximum):
    global _last_cleanup
    now=time.monotonic()
    with _lock:
        if now-_last_cleanup>WINDOW:
            for k in list(_buckets):
                if not _buckets[k] or now-_buckets[k][-1]>=WINDOW:
                    del _buckets[k]
            _last_cleanup=now
        bucket=_buckets[key]
        while bucket and now-bucket[0]>=WINDOW:
            bucket.popleft()
        if len(bucket)>=maximum:
            raise CommerceError("Too many requests. Please try again in a minute.",429,"rate_limit")
        bucket.append(now)

def limit_ip(request, bucket, default):
    ip=request.client.host if request.client else "unknown"
    limit((bucket,ip),max(1,int(os.getenv(bucket.upper()+"_RPM",str(default)))))
