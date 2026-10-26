# Problematic: Plugin registers itself on import
# my_plugin.py
from plugin_registry import register_plugin

@register_plugin("MyPlugin")
class MyPlugin:
    pass

# In main code:
lazy import my_plugin
# Plugin NOT registered yet - module not loaded!

# Better: Explicit discovery
# plugin_registry.py
def discover_plugins():
    from my_plugin import MyPlugin
    register_plugin(MyPlugin)

# In main code:
plugin_registry.discover_plugins()  # Explicit loading
