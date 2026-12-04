# context.py -- Block 1 + 2: what the model sees. SOUL.md is the system message of EVERY call, then the request,
# then tool results as they arrive (each clipped to MAX_TOOL_CHARS so one big result cannot fill the window).
import config


def soul():
    return config.SOUL_PATH.read_text(encoding="utf-8").strip()


def start_messages(request):
    return [{"role": "system", "content": soul()}, {"role": "user", "content": request}]


def clip(text, limit=None):
    limit = limit or config.MAX_TOOL_CHARS
    text = str(text)
    if len(text) <= limit:
        return text
    return text[:limit] + f"\n[clipped: {len(text) - limit} more characters not shown]"
