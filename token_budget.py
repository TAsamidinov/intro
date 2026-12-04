# token_budget.py -- Block 2: one hard token budget per request.
# Before each model call we RESERVE a pessimistic estimate; if it could cross TOKEN_BUDGET the call is never sent.
# After the call we replace the estimate by the real usage that Ollama reports.
import config


class BudgetExceeded(Exception):
    pass


def estimate(messages, max_tokens, tool_specs=None):
    """Pessimistic: 1 token per 3 characters of everything we send, plus the full reply cap."""
    chars = sum(len(str(m.get("content") or "")) + len(str(m.get("tool_calls") or "")) for m in messages)
    return (chars + len(str(tool_specs or ""))) // 3 + max_tokens


def dollars(tokens_in, tokens_out):
    """What these tokens would cost at the hosted price in config.py. The local Ollama bill is $0."""
    return tokens_in * config.PRICE_IN_PER_M / 1e6 + tokens_out * config.PRICE_OUT_PER_M / 1e6


class TokenBudget:
    def __init__(self, limit=None):
        self.limit = limit or config.TOKEN_BUDGET
        self.used = 0
        self.held = 0
        self.tokens_in = 0
        self.tokens_out = 0
        self.model_calls = 0

    def left(self):
        return self.limit - self.used - self.held

    def reserve(self, est):
        if est > self.left():
            raise BudgetExceeded(f"next model call may need {est} tokens, only {self.left()} of {self.limit} left")
        self.held += est

    def settle(self, est, usage):
        tin = getattr(usage, "prompt_tokens", 0) or 0
        tout = getattr(usage, "completion_tokens", 0) or 0
        self.held -= est
        self.used += tin + tout
        self.tokens_in += tin
        self.tokens_out += tout
        self.model_calls += 1
        return tin, tout

    def cancel(self, est):
        self.held -= est

    def charge_embedding(self, tokens):
        if tokens > self.left():
            raise BudgetExceeded(f"embedding needs {tokens} tokens, only {self.left()} left")
        self.used += tokens
        self.tokens_in += tokens
