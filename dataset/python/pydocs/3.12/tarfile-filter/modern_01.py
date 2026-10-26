with StatefulFilter() as filter_func:
    my_tar.extract(path, filter=filter_func)
