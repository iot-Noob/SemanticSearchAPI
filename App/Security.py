from datetime import datetime, timedelta, timezone
import asyncio
import jwt
from argon2 import PasswordHasher, exceptions as argon2_exceptions
from jose import JWTError, jwt
from fastapi import Depends, HTTPException, status
from passlib.context import CryptContext
from fastapi.security import HTTPBearer
from concurrent.futures import ThreadPoolExecutor

from App.CreateTable import Users
from App.SQL_Connector import session
from App.GetEnvDate import key, algo, exptime,memcost,parallelism,hashlength,salt_length 
from circuitbreaker import circuit, CircuitBreakerError
  
# Set default values if the configuration values are None
default_memcost = 65536  # Example default value
default_parallelism = 2  # Example default value
default_hashlength = 32  # Example default value
default_salt_length = 16  # Example default value

pwd_context = PasswordHasher(
    memory_cost=int(memcost) if memcost is not None else default_memcost,
    parallelism=int(parallelism) if parallelism is not None else default_parallelism,
    hash_len=int(hashlength) if hashlength is not None else default_hashlength,
    salt_len=int(salt_length) if salt_length is not None else default_salt_length
    
)

# Thread pool for blocking operations (password hashing, JWT)
_hash_executor = ThreadPoolExecutor(max_workers=8)

oauth2_scheme = HTTPBearer()


# Circuit breaker for external services
def circuit_breaker_failure_callback(failure_count: int):
    """Called when circuit breaker detects failures"""
    print(f"⚠️ Circuit breaker triggered! Failure count: {failure_count}")


def circuit_breaker_success_callback():
    """Called when circuit breaker resets to closed state"""
    print(f"✅ Circuit breaker reset - service recovered")


# Circuit breaker configuration
CIRCUIT_BREAKER_FAILURE_THRESHOLD = 5
CIRCUIT_BREAKER_RECOVERY_TIMEOUT = 60  # seconds


@circuit(failure_threshold=CIRCUIT_BREAKER_FAILURE_THRESHOLD, 
         recovery_timeout=CIRCUIT_BREAKER_RECOVERY_TIMEOUT,
         on_failure=circuit_breaker_failure_callback,
         on_success=circuit_breaker_success_callback)
async def async_verify_password(plain_password: str, hashed_password: str) -> bool:
    """Async password verification with circuit breaker protection"""
    loop = asyncio.get_event_loop()
    try:
        return await loop.run_in_executor(
            _hash_executor,
            lambda: pwd_context.verify(hash=hashed_password, password=plain_password)
        )
    except argon2_exceptions.VerifyMismatchError:
        return False
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Password verification failed due to {e}")


@circuit(failure_threshold=CIRCUIT_BREAKER_FAILURE_THRESHOLD, 
         recovery_timeout=CIRCUIT_BREAKER_RECOVERY_TIMEOUT,
         on_failure=circuit_breaker_failure_callback,
         on_success=circuit_breaker_success_callback)
async def async_get_password_hash(password: str) -> str:
    """Async password hashing with circuit breaker protection"""
    loop = asyncio.get_event_loop()
    return await loop.run_in_executor(
        _hash_executor,
        lambda: pwd_context.hash(password=password)
    )


def verify_password_sync(plain_password: str, hashed_password: str) -> bool:
    """Synchronous password verification (for backward compatibility)"""
    try:
        return pwd_context.verify(hash=hashed_password, password=plain_password)
    except argon2_exceptions.VerifyMismatchError:
        return False
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Password verification failed due to {e}")


def get_password_hash_sync(password):
    """Synchronous password hashing (for backward compatibility)"""
    return pwd_context.hash(password=password)


def get_user(username: str):
    try:
        user = session.query(
            Users.name,
            Users.password,
            Users.id 
        
        ).filter(Users.name == username).one_or_none()
  
        if user:
            return list(user)
        else:
            raise HTTPException(status_code=404, detail="User not found")
    except Exception as e:
        session.rollback()  # Ensure rollback in case of any other exceptions
        raise HTTPException(status_code=500, detail=f"An error occurred: {e}")


def authenticate_user(username: str, password: str):
    user =  get_user(username)
    
    if not user:
        return False
    if not  verify_password_sync(password, user[1]):
        return False
    return user


def create_access_token(data: dict, expires_delta: timedelta | None = None):
    to_encode = data.copy()
    if expires_delta:
        expire = datetime.now(timezone.utc) + expires_delta
    else:
        try:
            expire_minutes = int(exptime)  # Ensure exptime is an integer
        except ValueError:
            expire_minutes = (
                1320 
            )
        expire = datetime.now(timezone.utc) + timedelta(minutes=expire_minutes)

    to_encode.update({"exp": expire})
    encoded_jwt = jwt.encode(to_encode, key, algorithm=algo)
    return encoded_jwt


def decode_jwt(token: str):
    try:
        payload = jwt.decode(token, key, algorithms=[algo])
        return payload
    except JWTError as e:
        print(f"JWT Error: {e}")  # Log the error for debugging
        return None

def get_current_user(token: str = Depends(oauth2_scheme)):
    try:
       
        payload =  decode_jwt(str(token.credentials))
        
        if payload is None:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid token format"
            )

        expiration_time = payload.get("exp")
        if expiration_time is None:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Token has no expiration time",
            )

        expiration_datetime = datetime.fromtimestamp(expiration_time, timezone.utc)
        if expiration_datetime <= datetime.now(timezone.utc):
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED, detail="Token has expired"
            )

        username: str = payload.get("sub")
        id: str = payload.get("user_id")
        if not username:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Username not found in token",
            )

        return {"username": username, "id": id}
    except JWTError as e:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid token"
        )


def authenticte_token(token):
    try:
        ueq=session.query(Users.id,Users.disable).filter(Users.id==token['id']).one_or_none()
  
        
        if not ueq:
            raise HTTPException(
                status_code=404, detail="Invalid token: user does not exist"
            )

        user_id, disabled = ueq[0], ueq[1]

        if disabled:
            raise HTTPException(
                status_code=403,
                detail="Account is disabled: cannot perform any action ask admin ",
            )

        return token

    except HTTPException as http_exc:
        raise http_exc

    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Token validation error: {e}")
  

def get_user_role(token: str | None = None):
    role=session.query(Users.user_role).filter(Users.id==token['id']).one_or_none()
    return role[0]
