"""
Type aliases for the common dependency combinations used across routers.

Every endpoints module should import from here rather than depending on
`require_roles` directly, so the policy is defined in exactly one place.
"""

from typing import Annotated

from fastapi import Depends

from app.api.dependencies.auth import get_current_user, require_roles
from app.models.resources import User

# Any authenticated user (ADMIN, TEACHER, or STUDENT)
CurrentUser = Annotated[User, Depends(get_current_user)]

# Full administrator
AdminUser = Annotated[User, Depends(require_roles("ADMIN"))]

# Admins and teachers (e.g. timetable coordinators)
CoordinatorUser = Annotated[User, Depends(require_roles("ADMIN", "TEACHER"))]

# Anyone authenticated — used for read-only listings
ReadOnlyUser = Annotated[
    User,
    Depends(require_roles("ADMIN", "TEACHER", "STUDENT")),
]