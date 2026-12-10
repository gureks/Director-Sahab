import uuid

from pydantic import BaseModel, EmailStr


class LoginRequest(BaseModel):
    email: EmailStr
    password: str


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user_id: uuid.UUID
    email: EmailStr
    full_name: str
    workspace_id: uuid.UUID
    role: str


class UserMeResponse(BaseModel):
    user_id: uuid.UUID
    email: EmailStr
    full_name: str
    workspace_id: uuid.UUID
    role: str
