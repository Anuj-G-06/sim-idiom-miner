# current:
children = (child for path in self._paths for child in path.iterdir())

# proposed:
children = (*path.iterdir() for path in self._paths)
