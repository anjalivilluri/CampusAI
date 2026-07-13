import jwt
import requests
from fastapi import HTTPException, Security, status
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from app.core.config import settings

security_scheme = HTTPBearer()

# Cache Google public certificates for JWT verification
GOOGLE_CERTS_URL = "https://www.googleapis.com/robot/v1/metadata/x509/securetoken@system.gserviceaccount.com"
_public_keys_cache = {}

def get_google_public_keys():
    global _public_keys_cache
    if not _public_keys_cache:
        try:
            response = requests.get(GOOGLE_CERTS_URL, timeout=5)
            if response.status_code == 200:
                _public_keys_cache = response.json()
        except Exception:
            pass
    return _public_keys_cache

def verify_firebase_token(credentials: HTTPAuthorizationCredentials = Security(security_scheme)) -> dict:
    token = credentials.credentials
    
    # 1. Dev Bypass: Allow a mock token for local testing without Firebase config
    if token.startswith("mock-token-"):
        uid = token.replace("mock-token-", "")
        # Return a simulated decoded Firebase token
        return {
            "uid": uid,
            "email": f"{uid}@campusai.pro",
            "name": f"Demo User ({uid.capitalize()})",
            "email_verified": True
        }
        
    # 2. Production Firebase verification
    try:
        # Decode header to find key ID (kid)
        header = jwt.get_unverified_header(token)
        kid = header.get("kid")
        if not kid:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid token header: Missing 'kid'"
            )
            
        public_keys = get_google_public_keys()
        if kid not in public_keys:
            # Refresh cache once if key not found
            global _public_keys_cache
            _public_keys_cache = {}
            public_keys = get_google_public_keys()
            if kid not in public_keys:
                raise HTTPException(
                    status_code=status.HTTP_401_UNAUTHORIZED,
                    detail="Invalid token header: Unknown key ID"
                )
                
        public_key = public_keys[kid]
        
        # Verify Firebase JWT signature and claims
        # Audience is the Firebase project ID
        decoded_token = jwt.decode(
            token,
            public_key,
            algorithms=["RS256"],
            audience=settings.FIREBASE_PROJECT_ID,
            issuer=f"https://securetoken.google.com/{settings.FIREBASE_PROJECT_ID}"
        )
        
        return {
            "uid": decoded_token.get("sub"),
            "email": decoded_token.get("email"),
            "name": decoded_token.get("name", decoded_token.get("email", "").split("@")[0]),
            "email_verified": decoded_token.get("email_verified", False)
        }
        
    except jwt.ExpiredSignatureError:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Token has expired"
        )
    except jwt.InvalidTokenError as e:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=f"Invalid authentication token: {str(e)}"
        )
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=f"Authentication failed: {str(e)}"
        )
