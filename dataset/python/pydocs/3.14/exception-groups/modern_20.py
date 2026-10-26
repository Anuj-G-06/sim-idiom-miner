try:
    raise ExceptionGroup("eg", [ValueError('a')])
except* ValueError:
    raise KeyError('x')


try:
    raise ExceptionGroup("eg", [ValueError('a'), TypeError('b')])
except* ValueError:
    raise KeyError('x')
