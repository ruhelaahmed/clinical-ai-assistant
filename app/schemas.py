from pydantic import BaseModel, Field, AnyUrl
from typing import List, Optional

class AnalyzeRequest(BaseModel):
    text: str = Field(..., description="Symptom description or patient complaint")
    image_url: Optional[str] = Field(None, description="Public URL to an X-ray/MRI image (optional)")

class Condition(BaseModel):
    name: str
    likelihood: Optional[float] = Field(None, ge=0.0, le=1.0, description="Relative likelihood 0-1 (optional)")
    reason: Optional[str] = None

class AnalyzeResponse(BaseModel):
    conditions: List[Condition] = Field(..., description="List of possible conditions, ranked")
    explanation: str = Field(..., description="Human-readable explanation summarizing the reason behind the suspected conditions")
    suggested_tests: List[str] = Field(..., description="Recommended next tests or diagnostics")
    general_medicines: List[str] = Field(..., description="General/educational medicines or supportive measures (no prescriptions)")
    disclaimer: str = Field(..., description="Mandatory disclaimer")
    raw_model_output: Optional[str] = Field(None, description="Raw text output from the model (for debugging)")
