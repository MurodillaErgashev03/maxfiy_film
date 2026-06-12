from aiogram.fsm.state import State, StatesGroup


class AddCartoon(StatesGroup):
    type = State()
    code = State()
    title = State()
    description = State()
    video = State()
    caption = State()


class AddEpisode(StatesGroup):
    cartoon_code = State()
    video = State()


class DeleteCartoon(StatesGroup):
    code = State()


class EditCartoon(StatesGroup):
    code = State()
    field = State()
    value = State()


class Search(StatesGroup):
    code = State()


class AddAdmin(StatesGroup):
    user_id = State()
    name = State()


class Broadcast(StatesGroup):
    message = State()
    confirm = State()


class AddSubscription(StatesGroup):
    level = State()
    type = State()
    title = State()
    link = State()
    chat_id = State()
    target_count = State()


class Contact(StatesGroup):
    text = State()


class ReplyToUser(StatesGroup):
    text = State()


class PostToChannel(StatesGroup):
    code = State()
    button_text = State()
    content = State()
    channel = State()


class AddPostChannel(StatesGroup):
    channel_input = State()
