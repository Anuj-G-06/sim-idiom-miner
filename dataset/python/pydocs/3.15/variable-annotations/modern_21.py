from typing import Dict
class Player:
    __points: int
players: Dict[str, Player]

print(__annotations__)
# prints: {'players': typing.Dict[str, __main__.Player]}
print(Player.__annotations__)
# prints: {'_Player__points': <class 'int'>}
