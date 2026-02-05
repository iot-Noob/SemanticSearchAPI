from pydantic import BaseModel,Field
from typing import Dict, Optional, Any

class UploadPDFS(BaseModel):
    tags: Optional[Dict[str, Any]] = Field(None)
    additional_md: Optional[Dict[str, Any]] =  Field(None)