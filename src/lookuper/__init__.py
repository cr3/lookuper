"""Lookup nested data structures."""

import re
from collections import UserString
from collections.abc import (
    Callable,
    Iterable,
    Iterator,
    Mapping,
    Sequence,
    Set,
)
from functools import (
    reduce,
    singledispatch,
)
from operator import itemgetter
from typing import Any, ClassVar

Item = tuple[Any, Any]
RePattern = re.Pattern


class _Anything:
    """Callable class to match anything by always returning `True`.

    This is a singleton - there is only ever one of it.
    """

    _singleton: ClassVar['_Anything | None'] = None

    def __new__(cls) -> '_Anything':
        if _Anything._singleton is None:
            _Anything._singleton = super().__new__(cls)
        return _Anything._singleton

    def __call__(self, _: Any) -> bool:
        return True

    def __repr__(self) -> str:
        return 'ANYTHING'


anything = _Anything()
"""Callable to match anything by always returning `True`."""


class _Something:
    """Callable class to match equality with a value."""

    __slots__ = ('a',)

    def __init__(self, a: Any) -> None:
        self.a = a

    def __call__(self, b: Any) -> bool:
        return self.a == b

    def __repr__(self) -> str:
        return repr(self.a)


class Match:
    """Match a key/value pair."""

    __slots__ = (
        'key',
        'value',
    )

    key: Callable[[Any], bool]
    value: Callable[[Any], bool]

    def __init__(self, key: Any = anything, value: Any = anything) -> None:
        self.key = key if callable(key) else _Something(key)
        self.value = value if callable(value) else _Something(value)

    def __call__(self, key: Any, value: Any) -> bool:
        return self.key(key) and self.value(value)

    def __repr__(self) -> str:
        return f'{self.__class__.__name__}(key={self.key!r}, value={self.value!r})'


class _Star(UserString):
    pass


class _GlobStar(UserString):
    pass


# Lookup constants.
STAR = _Star('*')
GLOBSTAR = _GlobStar('**')


def lookup(data: Any, *targets: Any) -> Iterator[Any]:
    """Lookup a matching `target` in `data`."""
    return map(itemgetter(1), lookup_target(targets, anything, data))


@singledispatch
def lookup_data(data: Any) -> Iterable[Item]:
    return ()


@lookup_data.register(Mapping)
def _(data: Mapping[Any, Any]) -> Iterable[Item]:
    return data.items()


@lookup_data.register(Sequence)
def _(data: Sequence[Any]) -> Iterable[Item]:
    return enumerate(data)


@lookup_data.register(Set)
def _(data: Set[Any]) -> Iterable[Item]:
    return zip(data, data, strict=True)


# A `str` is a `Sequence`, so register a separate handler.
@lookup_data.register(str)
def _(data: str) -> Iterable[Item]:
    return ()


@singledispatch
def lookup_target(target: Any, key: Any, value: Any) -> Iterable[Item]:
    return lookup_target(Match(target), key, value)


@lookup_target.register(str)
def _(target: str, key: Any, value: Any) -> Iterable[Item]:
    if not target:
        return ()
    if target == '*':
        return lookup_target(STAR, key, value)
    if target == '**':
        return lookup_target(GLOBSTAR, key, value)
    return lookup_target(Match(re.sub(r'\\(\*)', r'\1', target)), key, value)


@lookup_target.register(Match)
def _(target: Match, key: Any, value: Any) -> Iterable[Item]:
    return (j for j in lookup_data(value) if target(*j))


@lookup_target.register(re.Pattern)
def _(target: re.Pattern[str], key: Any, value: Any) -> Iterable[Item]:
    return lookup_target(target.match, key, value)


@lookup_target.register(Sequence)
def _(target: Sequence[Any], key: Any, value: Any) -> Iterable[Item]:
    items: Iterable[Item] = ((key, value),)
    return reduce(
        lambda j, t: (m for k in j for m in lookup_target(t, *k)),
        target,
        items,
    )


@lookup_target.register(_Star)
def _(target: _Star, key: Any, value: Any) -> Iterable[Item]:
    return lookup_data(value)


@lookup_target.register(_GlobStar)
def _(target: _GlobStar, key: Any, value: Any) -> Iterable[Item]:
    return (
        (key, value),
        *(k for j in lookup_data(value) for k in lookup_target(target, *j)),
    )
