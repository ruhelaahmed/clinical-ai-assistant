# import os
# import json
# import re
# import base64
# import logging
# from typing import Optional, List
# from pathlib import Path

# import openai
# import requests

# from app.config import OPENAI_API_KEY, MODEL, PROVIDER, TEMPERATURE, MAX_TOKENS, UPLOADS_DIR
# from app.schemas import AnalyzeResponse, Condition

# # configure logging
# logging.basicConfig(level=logging.INFO)
# logger = logging.getLogger(__name__)

# # Load system prompt from prompt.yaml
# import yaml
# PROMPT_YAML_PATH = Path(__file__).parent / "prompt.yaml"
# with open(PROMPT_YAML_PATH, "r", encoding="utf-8") as fh:
#     PROMPT_DATA = yaml.safe_load(fh)
# SYSTEM_PROMPT = PROMPT_DATA.get("system_prompt", "").strip()

# # Configure OpenAI client (example). If using other provider, adapt here.
# if PROVIDER.lower() == "openai":
#     if not OPENAI_API_KEY:
#         logger.warning("OPENAI_API_KEY not set; OpenAI calls will fail until configured.")
#     openai.api_key = OPENAI_API_KEY

# # UTIL: find first JSON object in text (robust)
# def extract_json_from_text(text: str) -> Optional[str]:
#     # common approach: find outermost {...}
#     brace_stack = []
#     start = None
#     for i, ch in enumerate(text):
#         if ch == "{":
#             if start is None:
#                 start = i
#             brace_stack.append("{")
#         elif ch == "}":
#             if brace_stack:
#                 brace_stack.pop()
#                 if not brace_stack and start is not None:
#                     return text[start:i+1]
#     # fallback: regex for {...}
#     m = re.search(r"(\{(?:.|\s)*\})", text)
#     if m:
#         return m.group(1)
#     return None

# # Prepare a user message that includes either an image URL or a note about the saved file path.
# def prepare_user_message(text: str, image_path_or_url: Optional[str]) -> str:
#     if image_path_or_url:
#         # If this is a local file path, we will include an instruction to the model that the image can be accessed at that path.
#         # Note: For production, upload to public storage (S3/GCS) and pass a public URL or provider-specific file handle.
#         if os.path.exists(image_path_or_url):
#             # we will not embed raw image bytes in the prompt; instead instruct the model how the image can be passed.
#             msg = (
#                 f"Patient symptoms:\n{text}\n\n"
#                 f"Image: Local file available at path: {image_path_or_url}\n"
#                 f"(In production, pass a public URL or provider file reference so the model can access the image.)"
#             )
#         else:
#             # assume it's a public URL
#             msg = f"Patient symptoms:\n{text}\n\nImage URL: {image_path_or_url}"
#     else:
#         msg = f"Patient symptoms:\n{text}\n\n(No image provided.)"
#     return msg

# # Function to call OpenAI (or other provider). The implementation below uses OpenAI ChatCompletion API
# # but expects the model you specify to be multimodal-capable. If your chosen model requires a different call
# # (e.g., a "responses" endpoint or a different SDK), change this function accordingly.
# def call_openai_model(system_prompt: str, user_message: str) -> str:
#     # We wrap the prompt into messages and ask the model to output only strict JSON as instructed in prompt.yaml
#     messages = [
#         {"role": "system", "content": system_prompt},
#         {"role": "user", "content": user_message}
#     ]

#     logger.info("Calling OpenAI model %s", MODEL)
#     # Example: using ChatCompletion (if the model accepts images natively via special mechanism, provider-specific)
#     # Many multimodal models accept image inputs in specialized ways; adapt as necessary.
#     try:
#         resp = openai.ChatCompletion.create(
#             model=MODEL,
#             messages=messages,
#             temperature=TEMPERATURE,
#             max_tokens=MAX_TOKENS,
#             n=1
#         )
#         text = resp["choices"][0]["message"]["content"]
#         return text
#     except Exception as e:
#         logger.exception("OpenAI call failed: %s", e)
#         raise

# # Top-level analyze function called by routes (async).
# # Note: openai.ChatCompletion.create is blocking; if you want true async behavior, run in threadpool or use an async client.
# async def analyze_case(text: str, image_path_or_url: Optional[str] = None) -> AnalyzeResponse:
#     """
#     Analyze case using configured LLM provider.
#     Returns an AnalyzeResponse pydantic object.
#     """
#     # Build user message
#     user_msg = prepare_user_message(text, image_path_or_url)

#     # Call provider
#     raw_output = None
#     if PROVIDER.lower() == "openai":
#         raw_output = call_openai_model(SYSTEM_PROMPT, user_msg)
#     else:
#         # Placeholder: implement other providers here (Gemini, Anthropic)
#         raise RuntimeError(f"Provider '{PROVIDER}' not implemented in services.py")

#     # Attempt to extract JSON from output
#     json_blob = extract_json_from_text(raw_output or "")
#     parsed = None
#     if json_blob:
#         try:
#             parsed = json.loads(json_blob)
#         except Exception as e:
#             # If JSON parse fails, log and fall back to best effort extraction
#             logger.exception("Failed to parse JSON extracted from LLM output: %s", e)
#             parsed = None

#     # If parsed is None, build conservative fallback
#     if not parsed:
#         # We will craft a conservative fallback response to avoid breaking the API contract.
#         # Ask the model again to ONLY output JSON? (Could loop), but here we return a safe default.
#         fallback_disclaimer = "This is for educational purposes only and not a medical diagnosis. Consult a licensed healthcare professional."
#         # Minimal safe fallback: return unknown condition with the disclaimer and raw output for debugging.
#         response_obj = AnalyzeResponse(
#             conditions=[Condition(name="Uncertain/insufficient information", likelihood=None, reason="Model output could not be parsed into JSON.")],
#             explanation="The model's structured JSON could not be parsed. See raw_model_output for details.",
#             suggested_tests=["Clinical evaluation by a medical professional"],
#             general_medicines=[],
#             disclaimer=fallback_disclaimer,
#             raw_model_output=(raw_output or "")
#         )
#         return response_obj

#     # Normalize fields to match AnalyzeResponse
#     try:
#         # Conditions normalization
#         conditions_in = parsed.get("conditions", [])
#         conditions_list: List[Condition] = []
#         for c in conditions_in:
#             if isinstance(c, dict):
#                 name = c.get("name") or c.get("condition") or "Unknown"
#                 likelihood = c.get("likelihood")
#                 # convert percentages if provided as "73%" or strings
#                 if isinstance(likelihood, str):
#                     try:
#                         if likelihood.endswith("%"):
#                             likelihood = float(likelihood.strip().strip("%")) / 100.0
#                         else:
#                             likelihood = float(likelihood)
#                     except:
#                         likelihood = None
#                 # ensure between 0 and 1 if numeric
#                 if isinstance(likelihood, (int, float)):
#                     try:
#                         val = float(likelihood)
#                         if val > 1:
#                             # maybe it's 0-100 scale
#                             if val <= 100:
#                                 likelihood = val / 100.0
#                         else:
#                             likelihood = val
#                     except:
#                         likelihood = None
#                 reason = c.get("reason") or c.get("explanation") or None
#                 conditions_list.append(Condition(name=name, likelihood=likelihood, reason=reason))

#         explanation = parsed.get("explanation", "").strip()
#         suggested_tests = parsed.get("suggested_tests", []) or []
#         general_medicines = parsed.get("general_medicines", []) or []
#         disclaimer = parsed.get("disclaimer", "").strip()

#         # Ensure disclaimer contains required phrase; if not, append the mandated disclaimer
#         required_phrase = "This is for educational purposes only and not a medical diagnosis. Consult a licensed healthcare professional."
#         if required_phrase not in disclaimer:
#             disclaimer = disclaimer + " " + required_phrase if disclaimer else required_phrase

#         resp = AnalyzeResponse(
#             conditions=conditions_list if conditions_list else [Condition(name="Uncertain/No conditions extracted", likelihood=None, reason="No conditions were reliably parsed from the model output.")],
#             explanation=explanation or "No explanation was provided by the model.",
#             suggested_tests=suggested_tests if isinstance(suggested_tests, list) else [str(suggested_tests)],
#             general_medicines=general_medicines if isinstance(general_medicines, list) else [str(general_medicines)],
#             disclaimer=disclaimer,
#             raw_model_output=raw_output
#         )
#         return resp
#     except Exception as e:
#         logger.exception("Failed while normalizing parsed JSON: %s", e)
#         raise





import os
import json
import re
import base64
import logging
from typing import Optional, List
from pathlib import Path

# NOTE: Removed the 'openai' import
import requests
# NOTE: Added Headers for the MTUA API call
from requests.structures import CaseInsensitiveDict 


from app.config import OPENAI_API_KEY, MODEL, PROVIDER, TEMPERATURE, MAX_TOKENS, UPLOADS_DIR
from app.schemas import AnalyzeResponse, Condition

# configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# --- MTUA Configuration ---
# Use OPENAI_API_KEY from app.config as it's the expected API key/token.
# MTUA API Base URL (You may choose any of the alternates if needed)
MTUA_API_BASE = "https://api.mtuo.ai/v1/chat/completions" # Using the chat completions endpoint

# Load system prompt from prompt.yaml
import yaml
PROMPT_YAML_PATH = Path(__file__).parent / "prompt.yaml"
with open(PROMPT_YAML_PATH, "r", encoding="utf-8") as fh:
    PROMPT_DATA = yaml.safe_load(fh)
SYSTEM_PROMPT = PROMPT_DATA.get("system_prompt", "").strip()

# NOTE: Removed the 'openai.api_key = OPENAI_API_KEY' configuration

# UTIL: find first JSON object in text (robust)
def extract_json_from_text(text: str) -> Optional[str]:
    # common approach: find outermost {...}
    brace_stack = []
    start = None
    for i, ch in enumerate(text):
        if ch == "{":
            if start is None:
                start = i
            brace_stack.append("{")
        elif ch == "}":
            if brace_stack:
                brace_stack.pop()
                if not brace_stack and start is not None:
                    return text[start:i+1]
    # fallback: regex for {...}
    m = re.search(r"(\{(?:.|\s)*\})", text)
    if m:
        return m.group(1)
    return None

# Prepare a user message that includes either an image URL or a note about the saved file path.
def prepare_user_message(text: str, image_path_or_url: Optional[str]) -> str:
    # NOTE: This function remains mostly the same, but for true multimodal support
    # with MTUA, you would need to adjust the message payload to include the image
    # in the format MTUA expects (likely a list of content parts, including the image data/URL, similar to OpenAI's 'content' array for multimodal models).
    # Since the exact format for MTUA's multimodal input is not specified, we stick to text for now.
    
    # We will modify the return to produce the structured content expected by an API for multimodal input:
    content = [{"type": "text", "text": f"Patient symptoms:\n{text}"}]
    
    if image_path_or_url:
        # For a multimodal API call, we need the image to be base64-encoded or a public URL.
        # Since this code supports local paths, we must read and encode the local image.
        
        image_content = {"type": "image_url", "image_url": {"url": image_path_or_url}}
        
        # --- Handle Local File Paths (Requires Base64 Encoding) ---
        if os.path.exists(image_path_or_url):
            try:
                # Read local image and base64 encode it
                with open(image_path_or_url, "rb") as image_file:
                    base64_image = base64.b64encode(image_file.read()).decode("utf-8")
                
                # Use the Base64 data URI format for the API call
                data_uri = f"data:image/jpeg;base64,{base64_image}" # Assuming JPEG, but should use file's actual mime-type
                image_content["image_url"]["url"] = data_uri
                
                content[0]["text"] += "\n\n(Image provided as base64 data.)"
                
            except Exception as e:
                logger.error("Could not read and base64 encode local image at %s: %s", image_path_or_url, e)
                # Fallback to text prompt if image fails
                content[0]["text"] += f"\n\nImage: Local file available at path: {image_path_or_url} (Failed to load for API. Please use a public URL in production.)"
                
        else:
            # Assume it's a public URL already
            content[0]["text"] += f"\n\nImage URL: {image_path_or_url}"

        content.append(image_content)
        
    else:
        content[0]["text"] += "\n\n(No image provided.)"

    return content


# Function to call MTUA API (replaces call_openai_model)
def call_mtua_model(system_prompt: str, user_content: List[dict]) -> str:
    # The OpenAI compatible API expects a JSON payload
    messages = [
        {"role": "system", "content": system_prompt},
        {"role": "user", "content": user_content} # user_content is now the list of text/image parts
    ]
    
    payload = {
        "model": MODEL,
        "messages": messages,
        "temperature": TEMPERATURE,
        "max_tokens": MAX_TOKENS,
        # MTUA is likely compatible with the standard OpenAI API structure
    }

    # Set up headers with the API key
    headers = CaseInsensitiveDict()
    headers["Authorization"] = f"Bearer {OPENAI_API_KEY}"
    headers["Content-Type"] = "application/json"

    logger.info("Calling MTUA model %s at %s", MODEL, MTUA_API_BASE)

    try:
        response = requests.post(MTUA_API_BASE, headers=headers, json=payload, timeout=120)
        response.raise_for_status() # Raises an HTTPError for bad responses (4xx or 5xx)

        resp_json = response.json()
        
        # Check for the standard OpenAI-like response structure
        if 'choices' in resp_json and resp_json['choices']:
            text = resp_json["choices"][0]["message"]["content"]
            return text
        
        # Handle cases where MTUA might return a slightly different successful response (e.g., direct text)
        return json.dumps(resp_json) # Return raw JSON string if structure is unexpected, to be handled by extract_json_from_text

    except requests.exceptions.HTTPError as http_err:
        logger.exception("MTUA HTTP error occurred: %s - Response: %s", http_err, response.text)
        raise RuntimeError(f"MTUA API HTTP error: {response.text}") from http_err
    except Exception as e:
        logger.exception("MTUA call failed: %s", e)
        raise

# Top-level analyze function called by routes (async).
# NOTE: requests.post is blocking. For true async, you would use an async HTTP client (like httpx).
async def analyze_case(text: str, image_path_or_url: Optional[str] = None) -> AnalyzeResponse:
    """
    Analyze case using configured LLM provider.
    Returns an AnalyzeResponse pydantic object.
    """
    # Build user message content (now a list of dicts for multimodal)
    user_content = prepare_user_message(text, image_path_or_url)

    # Call provider
    raw_output = None
    if PROVIDER.lower() == "mtuo": # NOTE: Changed logic to check for 'mtua' or you could set PROVIDER="mtua" in app.config
        if not OPENAI_API_KEY:
            raise RuntimeError("API Key not set for MTUA provider.")
        raw_output = call_mtua_model(SYSTEM_PROMPT, user_content)
    elif PROVIDER.lower() == "openai":
        # Placeholder for old OpenAI logic, or you can remove this branch
        raise NotImplementedError("OpenAI provider is disabled in this branch.")
    else:
        raise RuntimeError(f"Provider '{PROVIDER}' not implemented in services.py")

    # The rest of the JSON extraction and normalization logic remains the same
    # ... (rest of the analyze_case function below remains unchanged) ...

    # Attempt to extract JSON from output
    json_blob = extract_json_from_text(raw_output or "")
    parsed = None
    if json_blob:
        try:
            parsed = json.loads(json_blob)
        except Exception as e:
            # If JSON parse fails, log and fall back to best effort extraction
            logger.exception("Failed to parse JSON extracted from LLM output: %s", e)
            parsed = None

    # If parsed is None, build conservative fallback
    if not parsed:
        # We will craft a conservative fallback response to avoid breaking the API contract.
        # Ask the model again to ONLY output JSON? (Could loop), but here we return a safe default.
        fallback_disclaimer = "This is for educational purposes only and not a medical diagnosis. Consult a licensed healthcare professional."
        # Minimal safe fallback: return unknown condition with the disclaimer and raw output for debugging.
        response_obj = AnalyzeResponse(
            conditions=[Condition(name="Uncertain/insufficient information", likelihood=None, reason="Model output could not be parsed into JSON.")],
            explanation="The model's structured JSON could not be parsed. See raw_model_output for details.",
            suggested_tests=["Clinical evaluation by a medical professional"],
            general_medicines=[],
            disclaimer=fallback_disclaimer,
            raw_model_output=(raw_output or "")
        )
        return response_obj

    # Normalize fields to match AnalyzeResponse
    try:
        # Conditions normalization
        conditions_in = parsed.get("conditions", [])
        conditions_list: List[Condition] = []
        for c in conditions_in:
            if isinstance(c, dict):
                name = c.get("name") or c.get("condition") or "Unknown"
                likelihood = c.get("likelihood")
                # convert percentages if provided as "73%" or strings
                if isinstance(likelihood, str):
                    try:
                        if likelihood.endswith("%"):
                            likelihood = float(likelihood.strip().strip("%")) / 100.0
                        else:
                            likelihood = float(likelihood)
                    except:
                        likelihood = None
                # ensure between 0 and 1 if numeric
                if isinstance(likelihood, (int, float)):
                    try:
                        val = float(likelihood)
                        if val > 1:
                            # maybe it's 0-100 scale
                            if val <= 100:
                                likelihood = val / 100.0
                            else:
                                likelihood = val
                        else:
                            likelihood = val
                    except:
                        likelihood = None
                reason = c.get("reason") or c.get("explanation") or None
                conditions_list.append(Condition(name=name, likelihood=likelihood, reason=reason))

        explanation = parsed.get("explanation", "").strip()
        suggested_tests = parsed.get("suggested_tests", []) or []
        general_medicines = parsed.get("general_medicines", []) or []
        disclaimer = parsed.get("disclaimer", "").strip()

        # Ensure disclaimer contains required phrase; if not, append the mandated disclaimer
        required_phrase = "This is for educational purposes only and not a medical diagnosis. Consult a licensed healthcare professional."
        if required_phrase not in disclaimer:
            disclaimer = disclaimer + " " + required_phrase if disclaimer else required_phrase

        resp = AnalyzeResponse(
            conditions=conditions_list if conditions_list else [Condition(name="Uncertain/No conditions extracted", likelihood=None, reason="No conditions were reliably parsed from the model output.")],
            explanation=explanation or "No explanation was provided by the model.",
            suggested_tests=suggested_tests if isinstance(suggested_tests, list) else [str(suggested_tests)],
            general_medicines=general_medicines if isinstance(general_medicines, list) else [str(general_medicines)],
            disclaimer=disclaimer,
            raw_model_output=raw_output
        )
        return resp
    except Exception as e:
        logger.exception("Failed while normalizing parsed JSON: %s", e)
        raise