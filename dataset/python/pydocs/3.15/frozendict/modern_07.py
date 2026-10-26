import copy
d = frozendict(mutable=[])
shallow_copy = d.copy()
deep_copy = copy.deepcopy(d)
d['mutable'].append('modified')
d
shallow_copy  # modified!
deep_copy     # unchanged
