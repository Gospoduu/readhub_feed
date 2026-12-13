# src/interfaces/api/dependencies/auth.py

from functools import lru_cache
from typing import Annotated
from uuid import UUID

import jwt
from cryptography.hazmat.primitives.serialization import (
    load_pem_public_key,
)
from cryptography.hazmat.primitives.asymmetric.rsa import (
    RSAPublicKey,
)
from fastapi import Depends, HTTPException
from fastapi.security import (
    HTTPAuthorizationCredentials,
    HTTPBearer,
)

from src.settings.auth import AuthVerificationSettings


bearer = HTTPBearer(auto_error=False)


@lru_cache
def get_auth_settings() -> AuthVerificationSettings:
    return AuthVerificationSettings()


@lru_cache
def get_public_keys() -> dict[str, RSAPublicKey]:
    settings = get_auth_settings()
    keys = {}

    for key_id, path in settings.public_key_paths.items():
        key = load_pem_public_key(path.read_bytes())

        if not key_id or not isinstance(key, RSAPublicKey):
            raise ValueError('Invalid JWT public key configuration')

        keys[key_id] = key

    return keys


def unauthorized() -> HTTPException:
    return HTTPException(
        status_code=401,
        detail='Invalid or expired access token',
        headers={'WWW-Authenticate': 'Bearer'},
    )


def get_current_user_id(
    credentials: Annotated[
        HTTPAuthorizationCredentials | None,
        Depends(bearer),
    ],
) -> UUID:
    if credentials is None or credentials.scheme.lower() != 'bearer':
        raise unauthorized()

    # Ошибки конфигурации не превращаем в ошибки токена.
    settings = get_auth_settings()
    public_keys = get_public_keys()

    try:
        token = credentials.credentials
        header = jwt.get_unverified_header(token)

        if header.get('alg') != 'RS256':
            raise unauthorized()

        key_id = header.get('kid')
        if not isinstance(key_id, str):
            raise unauthorized()

        public_key = public_keys.get(key_id)
        if public_key is None:
            raise unauthorized()

        payload = jwt.decode(
            token,
            public_key,
            algorithms=['RS256'],
            issuer=settings.issuer,
            audience=settings.audience,
            options={
                'require': [
                    'sub',
                    'sid',
                    'type',
                    'iat',
                    'exp',
                    'iss',
                    'aud',
                ],
            },
        )

        if payload['type'] != 'access':
            raise unauthorized()

        if not isinstance(payload['sub'], str):
            raise unauthorized()

        if not isinstance(payload['sid'], str):
            raise unauthorized()

        user_id = UUID(payload['sub'])
        UUID(payload['sid'])

        return user_id

    except (jwt.InvalidTokenError, ValueError, TypeError, KeyError) as exc:
        raise unauthorized() from exc