"""业务层异常：接口层负责翻译成 HTTP 状态码。"""


class PhoneAlreadyExists(Exception):
    pass


class EmailAlreadyExists(Exception):
    pass


class ThreadNotFound(Exception):
    pass


class ThreadNotOwned(Exception):
    pass
