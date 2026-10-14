def __annotate__(self, format):
    ann = inspect.get_annotations(self.wrapped_fn, format)
    if "arg" in ann:
        del ann["arg"]
    return ann
