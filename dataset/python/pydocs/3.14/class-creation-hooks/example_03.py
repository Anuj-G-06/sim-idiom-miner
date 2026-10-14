class QuestBase:
    # this is implicitly a @classmethod (see below for motivation)
    def __init_subclass__(cls, swallow, **kwargs):
        cls.swallow = swallow
        super().__init_subclass__(**kwargs)


class Quest(QuestBase, swallow="african"):
    pass


Quest.swallow

import weakref


class WeakAttribute:
    def __get__(self, instance, owner):
        return instance.__dict__[self.name]()

    def __set__(self, instance, value):
        instance.__dict__[self.name] = weakref.ref(value)

    # this is the new initializer:
    def __set_name__(self, owner, name):
        self.name = name


class TreeNode:
    parent = WeakAttribute()

    def __init__(self, parent):
        self.parent = parent
