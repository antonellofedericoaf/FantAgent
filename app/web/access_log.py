"""Keep authentication callback parameters out of HTTP access logs."""
from copy import deepcopy
import logging
from uvicorn.config import LOGGING_CONFIG


class HideQueryStrings(logging.Filter):
    def filter(self, record):
        if isinstance(record.args, tuple) and len(record.args) == 5 and isinstance(record.args[2], str):
            args = list(record.args)
            args[2] = args[2].split('?', 1)[0]
            record.args = tuple(args)
        return True


def logging_config():
    config = deepcopy(LOGGING_CONFIG)
    config.setdefault('filters', {})['hide_queries'] = {'()': 'app.web.access_log.HideQueryStrings'}
    config['handlers']['access'].setdefault('filters', []).append('hide_queries')
    return config
