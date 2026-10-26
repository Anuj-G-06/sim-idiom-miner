# With eager import - error at import statement
import broken_module  # ImportError raised here

# With lazy import - error deferred
lazy import broken_module
print("Import succeeded")
broken_module.foo()  # ImportError raised here on use
