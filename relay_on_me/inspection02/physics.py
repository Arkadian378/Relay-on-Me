"""Local Inspection 02 wheel settings, independent of other experiments."""
from relay_on_me.local_motion import ROLES

WHEEL_TORQUE_NM = 0.16  # Experimental simulation limit, not a measured Beast specification.


def configure_drive(model):
    """Set symmetric torque limits on the eight local wheel velocity servos."""
    for role in ROLES:
        for i in range(4):
            drive = model.actuator(f"{role}_drive_{i}")
            drive.forcerange[:] = (-WHEEL_TORQUE_NM, WHEEL_TORQUE_NM)
