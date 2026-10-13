system_defaults = {'color': 'blue', 'count': 8}
user_defaults = {'color': 'yellow'}
overrides = {'count': 5}
configuration_sets = [system_defaults, user_defaults, overrides]
{**d for d in configuration_sets}
