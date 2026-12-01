
class ContextIntegrityError(RuntimeError):
    def __init__(self, message):
        super().__init__(message)
        self.message = message

class ContextCapacityExceededError(RuntimeError):
    def __init__(self, message):
        super().__init__(message)
        self.message = message