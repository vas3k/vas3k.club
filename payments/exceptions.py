class PaymentException(Exception):
    pass


class PaymentNotFound(PaymentException):
    pass
