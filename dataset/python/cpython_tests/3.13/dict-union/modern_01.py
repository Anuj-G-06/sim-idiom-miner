import collections
import collections.abc
import gc
import pickle
import random
import string
import sys
import unittest
import weakref
from test import support
from test.support import import_helper, get_c_recursion_limit
from test import mapping_tests


def test_merge_operator(self):

    a = {0: 0, 1: 1, 2: 1}
    b = {1: 1, 2: 2, 3: 3}

    c = a.copy()
    c |= b

    self.assertEqual(a | b, {0: 0, 1: 1, 2: 2, 3: 3})
    self.assertEqual(c, {0: 0, 1: 1, 2: 2, 3: 3})

    c = b.copy()
    c |= a

    self.assertEqual(b | a, {1: 1, 2: 1, 3: 3, 0: 0})
    self.assertEqual(c, {1: 1, 2: 1, 3: 3, 0: 0})

    c = a.copy()
    c |= [(1, 1), (2, 2), (3, 3)]

    self.assertEqual(c, {0: 0, 1: 1, 2: 2, 3: 3})

    self.assertIs(a.__or__(None), NotImplemented)
    self.assertIs(a.__or__(()), NotImplemented)
    self.assertIs(a.__or__("BAD"), NotImplemented)
    self.assertIs(a.__or__(""), NotImplemented)

    self.assertRaises(TypeError, a.__ior__, None)
    self.assertEqual(a.__ior__(()), {0: 0, 1: 1, 2: 1})
    self.assertRaises(ValueError, a.__ior__, "BAD")
    self.assertEqual(a.__ior__(""), {0: 0, 1: 1, 2: 1})
