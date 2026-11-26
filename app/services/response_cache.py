import threading
import time


class ResponseCache:
    MAX_ITEMS = 512
    _lock = threading.RLock()
    _items = {}

    @classmethod
    def get(cls, key):
        with cls._lock:
            item = cls._items.get(key)
            if not item or item[0] <= time.monotonic():
                cls._items.pop(key, None)
                return None
            return item[1]

    @classmethod
    def set(cls, key, value, ttl=45):
        with cls._lock:
            now = time.monotonic()
            for expired in [name for name, item in cls._items.items() if item[0] <= now]:
                del cls._items[expired]
            if key not in cls._items and len(cls._items) >= cls.MAX_ITEMS:
                oldest = min(cls._items, key=lambda name: cls._items[name][0])
                del cls._items[oldest]
            cls._items[key] = (now + ttl, value)
        return value

    @classmethod
    def clear_prefix(cls, prefix):
        with cls._lock:
            for key in list(cls._items):
                if key.startswith(prefix):
                    cls._items.pop(key, None)
