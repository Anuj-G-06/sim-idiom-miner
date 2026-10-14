class Bot: ...


BotT = TypeVar("BotT", bound=Bot, default=Bot)


class Context(Generic[BotT]):
    bot: BotT


class MyBot(Bot): ...


reveal_type(
    Context().bot
)  # type is Bot  # notice this is not Any which is what it would be currently
reveal_type(Context[MyBot]().bot)  # type is MyBot
