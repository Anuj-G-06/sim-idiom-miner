import collections
import collections.abc
import gc
import pickle
import random
import re
import string
import sys
import unittest
import weakref
from test import support
from test.support import import_helper
from test import mapping_tests


class FrozenDictTests(unittest.TestCase):
    def test_constructor(self):
        # frozendict.__init__() has no effect
        d = frozendict(a=1, b=2, c=3)
        d.__init__(x=1)
        self.assertEqual(d, frozendict(a=1, b=2, c=3))

        # dict constructor cannot be used on frozendict
        with self.assertRaises(TypeError):
            dict.__init__(d, x=1)

        # Avoid copy if it's frozendict type
        d2 = frozendict(d)
        self.assertIs(d2, d)
        d2 = FrozenDict(d)
        self.assertIsNot(d2, d)
        self.assertEqual(d2, d)

    def test_copy(self):
        d = frozendict(x=1, y=2)
        d2 = d.copy()
        self.assertIs(d2, d)

        d = FrozenDict(x=1, y=2)
        d2 = d.copy()
        self.assertIsNot(d2, d)
        self.assertEqual(d2, frozendict(x=1, y=2))
        self.assertEqual(type(d2), frozendict)

    def test_merge(self):
        # test "a | b" operator
        self.assertEqual(frozendict(x=1) | frozendict(y=2),
                         frozendict({'x': 1, 'y': 2}))
        self.assertEqual(frozendict(x=1) | dict(y=2),
                         frozendict({'x': 1, 'y': 2}))
        self.assertEqual(frozendict(x=1, y=2) | frozendict(y=5),
                         frozendict({'x': 1, 'y': 5}))
        self.assertEqual(FrozenDict(x=1, y=2) | FrozenDict(y=5),
                         frozendict({'x': 1, 'y': 5}))

        fd = frozendict(x=1, y=2)
        self.assertIs(fd | frozendict(), fd)
        self.assertIs(fd | {}, fd)
        self.assertIs(frozendict() | fd, fd)

        fd = FrozenDict(x=1, y=2)
        self.assertEqual(fd | frozendict(), fd)
        self.assertEqual(fd | {}, fd)
        self.assertEqual(frozendict() | fd, fd)

        # gh-149676: Test hash(frozendict | frozendict)
        a = frozendict({"a": 1})
        b = frozendict({"b": 2})
        self.assertEqual(hash(a | b), hash(frozendict({"a": 1, "b": 2})))

    def test_update(self):
        # test "a |= b" operator
        d = frozendict(x=1)
        copy = d
        self.assertIs(copy, d)
        d |= frozendict(y=2)
        self.assertIsNot(copy, d)
        self.assertEqual(d, frozendict({'x': 1, 'y': 2}))
        self.assertEqual(copy, frozendict({'x': 1}))

    def test_items_xor(self):
        # test "a ^ b" operator on items views
        res = frozendict(a=1, b=2).items() ^ frozendict(b=2, c=3).items()
        self.assertEqual(res, {('a', 1), ('c', 3)})

    def test_repr(self):
        d = frozendict()
        self.assertEqual(repr(d), "frozendict()")

        d = frozendict(x=1, y=2)
        self.assertEqual(repr(d), "frozendict({'x': 1, 'y': 2})")

        d = FrozenDict(x=1, y=2)
        self.assertEqual(repr(d), "FrozenDict({'x': 1, 'y': 2})")

    def test_hash(self):
        # hash() doesn't rely on the items order
        self.assertEqual(hash(frozendict(x=1, y=2)),
                         hash(frozendict(y=2, x=1)))

        # Check that hash() computes the hash of (key, value) pairs
        cases = [
            frozendict(a=False, b=True, c=True),
            frozendict(a=True, b=False, c=True),
            frozendict(a=True, b=True, c=False),
            frozendict({False: "a", "b": True, "c": True}),
            frozendict({"a": "b", False: True, True: "c"}),
        ]
        hashes = {hash(fd) for fd in cases}
        self.assertEqual(len(hashes), len(cases))

        fd = frozendict(x=[1], y=[2])
        with self.assertRaisesRegex(TypeError, "unhashable type: 'list'"):
            hash(fd)

    @support.cpython_only
    def test_hash_cpython(self):
        # Check that hash(frozendict) implementation is:
        # hash(frozenset(fd.items()))
        for fd in (
            frozendict(),
            frozendict(x=1, y=2),
            frozendict(y=2, x=1),
            frozendict(a=False, b=True, c=True),
            frozendict.fromkeys('abc'),
        ):
            with self.subTest(fd=fd):
                self.assertEqual(hash(fd), hash(frozenset(fd.items())))

    def test_fromkeys(self):
        self.assertEqual(frozendict.fromkeys('abc'),
                         frozendict(a=None, b=None, c=None))

        # Subclass which overrides the constructor
        created = frozendict(x=1)
        class FrozenDictSubclass(frozendict):
            def __new__(cls, *args, **kwargs):
                if args or kwargs:
                    return super().__new__(cls, *args, **kwargs)
                else:
                    return created

        fd = FrozenDictSubclass.fromkeys("abc")
        self.assertEqual(fd, frozendict(x=1, a=None, b=None, c=None))
        self.assertEqual(type(fd), FrozenDictSubclass)
        self.assertEqual(created, frozendict(x=1))

        fd = FrozenDictSubclass.fromkeys(frozendict(y=2))
        self.assertEqual(fd, frozendict(x=1, y=None))
        self.assertEqual(type(fd), FrozenDictSubclass)
        self.assertEqual(created, frozendict(x=1))

        # Dict subclass with a constructor which returns a frozendict
        # by default
        class DictSubclass(dict):
            def __new__(cls, *args, **kwargs):
                if args or kwargs:
                    return super().__new__(cls, *args, **kwargs)
                else:
                    return created

        fd = DictSubclass.fromkeys("abc")
        self.assertEqual(fd, frozendict(x=1, a=None, b=None, c=None))
        self.assertEqual(type(fd), DictSubclass)
        self.assertEqual(created, frozendict(x=1))

        # Subclass which doesn't override the constructor
        class FrozenDictSubclass2(frozendict):
            pass

        fd = FrozenDictSubclass2.fromkeys("abc")
        self.assertEqual(fd, frozendict(a=None, b=None, c=None))
        self.assertEqual(type(fd), FrozenDictSubclass2)

    def test_pickle(self):
        for proto in range(pickle.HIGHEST_PROTOCOL + 1):
            for fd in (
                frozendict(),
                frozendict(x=1, y=2),
                FrozenDict(x=1, y=2),
                FrozenDictSlots(x=1, y=2),
            ):
                if type(fd) == FrozenDict:
                    fd.attr = 123
                if type(fd) == FrozenDictSlots:
                    fd.slot_attr = 456
                with self.subTest(fd=fd, proto=proto):
                    if proto >= 2:
                        p = pickle.dumps(fd, proto)
                        fd2 = pickle.loads(p)
                        self.assertEqual(fd2, fd)
                        self.assertEqual(type(fd2), type(fd))
                        if type(fd) == FrozenDict:
                            self.assertEqual(fd2.attr, 123)
                        if type(fd) == FrozenDictSlots:
                            self.assertEqual(fd2.slot_attr, 456)
                    else:
                        # protocol 0 and 1 don't support frozendict
                        with self.assertRaises(TypeError):
                            pickle.dumps(fd, proto)

    def test_pickle_iter(self):
        fd = frozendict(c=1, b=2, a=3, d=4, e=5, f=6)
        for method_name in (None, 'keys', 'values', 'items'):
            if method_name is not None:
                meth = getattr(fd, method_name)
            else:
                meth = lambda: fd
            expected = list(meth())[1:]
            for proto in range(pickle.HIGHEST_PROTOCOL + 1):
                with self.subTest(method_name=method_name, protocol=proto):
                    it = iter(meth())
                    next(it)
                    p = pickle.dumps(it, proto)
                    unpickled = pickle.loads(p)
                    self.assertEqual(list(unpickled), expected)
                    self.assertEqual(list(it), expected)

    def test_unhashable_key(self):
        d = frozendict(a=1)
        key = [1, 2, 3]

        def check_unhashable_key():
            msg = "cannot use 'list' as a frozendict key (unhashable type: 'list')"
            return self.assertRaisesRegex(TypeError, re.escape(msg))

        with check_unhashable_key():
            key in d
        with check_unhashable_key():
            d[key]
        with check_unhashable_key():
            d.get(key)

        # Only TypeError exception is overridden,
        # other exceptions are left unchanged.
        class HashError:
            def __hash__(self):
                raise KeyError('error')

        key2 = HashError()
        with self.assertRaises(KeyError):
            key2 in d
        with self.assertRaises(KeyError):
            d[key2]
        with self.assertRaises(KeyError):
            d.get(key2)
