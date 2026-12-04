# tests/fake_llm.py -- a scripted stand-in for Ollama so the offline tests need no model and no network.
# Chat replies are popped from a script; embeddings are a bag-of-words hash, good enough to test retrieval plumbing.
import hashlib
import itertools
import json
from types import SimpleNamespace as NS

_ids = itertools.count(1)


def tool_reply(name, **args):
    call = NS(id=f"call_{next(_ids)}", function=NS(name=name, arguments=json.dumps(args)))
    return NS(content="", tool_calls=[call])


def text_reply(text):
    return NS(content=text, tool_calls=None)


def _vec(text, dim=64):
    v = [0.0] * dim
    for w in text.lower().split():
        v[int(hashlib.md5(w.strip(".,:;?!").encode()).hexdigest(), 16) % dim] += 1.0
    return v


class FakeLLM:
    def __init__(self, script=()):
        self.script = list(script)
        self.sent = []
        self.chat = NS(completions=NS(create=self._chat))
        self.embeddings = NS(create=self._embed)

    def _chat(self, **kw):
        self.sent.append(kw)
        msg = self.script.pop(0) if self.script else text_reply("I could not find that in the budget records.")
        return NS(choices=[NS(message=msg)], usage=NS(prompt_tokens=400, completion_tokens=40))

    def _embed(self, model, input):
        return NS(data=[NS(embedding=_vec(t)) for t in input], usage=NS(prompt_tokens=10 * len(input)))
