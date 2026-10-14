class QuestBase:
    # this is implicitly a @classmethod (see below for motivation)
    def __init_subclass__(cls, swallow, **kwargs):
        cls.swallow = swallow
        super().__init_subclass__(**kwargs)


class Quest(QuestBase, swallow="african"):
    pass


Quest.swallow
