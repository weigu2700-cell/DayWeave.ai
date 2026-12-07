
class TaskNotFoundError(Exception):
    """任务不存在或当前用户无权访问。"""


class InvalidTaskTimeError(ValueError):
    """任务时间约束不合法。"""


class TaskCreateIdempotencyConflictError(ValueError):
    """同一用户已用此幂等键提交了不同的任务创建请求。"""


class ScheduleConflictError(ValueError):
    """任务状态或排程规则发生业务冲突。"""


class EmailAlreadyExistsError(ValueError):
    """邮箱已被注册。"""


class InvalidCredentialsError(ValueError):
    """邮箱或密码错误。"""


class RateLimitExceededError(Exception):
    """登录请求过于频繁，已触发固定窗口限流。"""

class ConversationNotFoundError(Exception):
    """会话不存在或当前用户无权访问。"""

class ConversationBusyError(Exception):
    ...

class ConversationRunStateError(Exception):
    """会话运行状态不允许当前操作。"""
