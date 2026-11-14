import asyncio
from types import SimpleNamespace as NS

from comparsa import llm


class _Stream:
    def __init__(self, deltas):
        self.deltas = deltas

    def __aiter__(self):
        async def gen():
            for d in self.deltas:
                yield NS(usage=None, choices=[NS(delta=NS(**d))])
        return gen()


class _Client:
    def __init__(self, deltas):
        self.chat = NS(completions=NS(create=self._create))
        self.deltas = deltas

    async def _create(self, **kw):
        return _Stream(self.deltas)


def _run(deltas):
    got = []
    text, usage = asyncio.run(llm._stream(_Client(deltas), {}, 0.0, got.append))
    return text, usage, got


def test_stream_reads_content():
    text, usage, got = _run([{"content": "Hello"}, {"content": " world"}])
    assert text == "Hello world" and "fallback" not in usage and got == ["Hello", " world"]


def test_stream_falls_back_to_reasoning_when_content_is_empty():
    text, usage, got = _run([{"content": ""}, {"reasoning": "Hello"}, {"reasoning": "!"}, {"reasoning": "<turn|>"}])
    assert text == "Hello!" and usage["fallback"] == "reasoning" and got == ["Hello!"]
