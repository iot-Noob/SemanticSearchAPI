from pydantic import BaseModel,Field
from typing import List,Dict,Optional

class ChromaQuery(BaseModel):
    query:str
    collec_name:str=Field("all_datasheets")
    res:int=5
 
