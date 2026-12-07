
from pydantic import BaseModel, ConfigDict


class UserResponse(BaseModel):
    """
    Safe user information returned by the API.
    Never expose password hashes.
    """

    id: int
    full_name: str
    email: str | None
    enrollment_number: str | None
    role: str
    is_active: bool

    model_config = ConfigDict(
        from_attributes=True
    )
