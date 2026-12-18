from typing import Literal

from pydantic import AwareDatetime, BaseModel, Field


class UserProfile(BaseModel):
    """A signed-in user's own profile. Only that user may see it."""

    id: str
    username: str
    email: str
    name: str
    avatar_url: str | None
    status: Literal["active", "banned"]
    edu_verified: bool
    created_at: AwareDatetime


class GoogleSignInRequest(BaseModel):
    # The "credential" string Google Identity Services gives the browser.
    id_token: str = Field(min_length=1)


class DevSignInRequest(BaseModel):
    email: str = Field(pattern=r"^[^@\s]+@[^@\s]+$", max_length=254)
    name: str | None = Field(default=None, max_length=80)


class SeedSignInRequest(BaseModel):
    username: str = Field(min_length=1, max_length=254)
    passcode: str = Field(min_length=1, max_length=254)


class SignInResponse(BaseModel):
    user: UserProfile
    # Web pages use the cookie; Android and other clients send this token
    # as "Authorization: Bearer <access_token>".
    access_token: str
    token_type: Literal["bearer"] = "bearer"
    expires_in: int
    is_new_user: bool


class AuthConfig(BaseModel):
    google_client_id: str | None
    dev_login_enabled: bool
    seed_login_enabled: bool
