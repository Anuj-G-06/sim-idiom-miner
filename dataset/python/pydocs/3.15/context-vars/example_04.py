def copy_context():
    ts: PyThreadState = PyThreadState_Get()
    return ts.context.copy()
