"""Historical motor-test ordering for offline review, never hardware control."""


def one_motor(motor):
    if type(motor) is not int or motor not in range(1, 7):
        raise ValueError("motor must be 1..6")
    return tuple((motor, angle) for angle in (90, -90, 180, 180))


def single_motor_suite():
    """Reproduce the 48 sequential moves, excluding unqualified pair moves."""
    commands = []
    for motor in range(1, 7):
        commands.extend(one_motor(motor))
    commands.extend((motor, 90) for motor in range(1, 7))
    commands.extend((motor, -90) for motor in range(6, 0, -1))
    mixed = (90, -90, 180, -90, 90, 180)
    commands.extend((motor, mixed[motor - 1]) for motor in range(1, 7))
    commands.extend((motor, 180 if mixed[motor - 1] == 180 else -mixed[motor - 1])
                    for motor in range(6, 0, -1))
    return tuple(commands)
